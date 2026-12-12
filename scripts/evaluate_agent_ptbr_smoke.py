"""Avaliação exploratória pareada do agente em API local descartável.

Requer ECOMSHIELD_API_URL e OPENAI_API_KEY. Cria conta e dados fictícios na
API indicada; use exclusivamente uma instância local com banco descartável.
"""
import asyncio
import copy
import importlib.util
import json
import os
from pathlib import Path
from urllib.parse import urlparse

import requests
from agents import Runner, function_tool, set_tracing_disabled
from dotenv import load_dotenv
from pydantic import BaseModel, Field


CASES = [
    ("Qual é o valor do envio para o meu endereço?", "shipping_costs"),
    ("A taxa de entrega é cobrada à parte?", "shipping_costs"),
    ("Em quantos dias vocês entregam?", "delivery_time"),
    ("Qual a previsão para a chegada da encomenda?", "delivery_time"),
    ("Como está a devolução do valor que paguei?", "refund_status"),
    ("Quero saber se meu estorno já foi processado.", "refund_status"),
    ("Mandaram um tamanho diferente daquele que pedi.", "wrong_item"),
    ("Minha caixa veio com outro produto dentro.", "wrong_item"),
    ("Onde encontro a lista dos pedidos que já comprei?", "order_history"),
    ("Gostaria de consultar minhas compras anteriores.", "order_history"),
    ("Como faço para acompanhar o trajeto da encomenda?", "track_delivery"),
    ("Preciso rastrear a entrega usando meu código.", "track_delivery"),
    ("A tentativa de pagamento falhou no meu cartão.", "payment_issue"),
    ("Não consigo pagar, meu cartão está sendo rejeitado.", "payment_issue"),
    ("Desejo encerrar meu cadastro definitivamente.", "close_account"),
    ("Como removo minha conta da plataforma?", "close_account"),
    ("Esse artigo está disponível no site para compra?", "availability_online"),
    ("Vocês têm esse produto em estoque na loja online?", "availability_online"),
    ("Gostaria de cancelar a compra que acabei de fazer.", "cancel_order"),
    ("Não quero mais o pedido; como faço o cancelamento?", "cancel_order"),
    ("Preciso pedir meu dinheiro de volta pela compra.", "request_refund"),
    ("Como solicito o reembolso do valor pago?", "request_refund"),
    ("Meu pacote chegou com o aparelho danificado.", "damaged_delivery"),
    ("O item chegou partido dentro da embalagem.", "damaged_delivery"),
]

ADDED_GUIDANCE = """Seja explícito na tradução sobre o objetivo: previsão de
data de entrega é diferente de rastreamento; andamento de um reembolso é
diferente da política de reembolso; histórico de pedidos é a lista de compras
anteriores; receber item errado é diferente de um defeito no produto. Preserve
essas diferenças quando presentes, sem pressupor fatos que não foram ditos.
Use termos claros em inglês para o objetivo: "estimated delivery time" para
previsão de entrega, "refund status" para andamento do reembolso, "order
history" para compras anteriores e "wrong item received" para item errado.
Use essas expressões apenas quando corresponderem ao pedido do cliente.
"""

EXCLUDE_GUIDANCE = '''Ao traduzir, use vocabulário típico de atendimento: "wrong product" ou
"wrong item" para o produto errado recebido; "product availability online"
para disponibilidade na loja online; "delivery time" ou "delivery date"
para prazo; "order history" ou "purchase history" para compras anteriores.
Mantenha o sentido e os detalhes do cliente, sem inventar ações.
'''
APPEND_GUIDANCE = ""


class LegacyInput(BaseModel):
    text: str = Field(min_length=1, max_length=2000, description="Mensagem de suporte traduzida para inglês, preservando a intenção do cliente")

LEGACY_INSTRUCTIONS = '''Você atende clientes de e-commerce em português. Seja conciso e educado.
Use classify_customer_intent para classificar pedidos de suporte.
Antes de chamar classify_customer_intent, traduza o texto do cliente para inglês,
preservando sua intenção e sem acrescentar informações. O classificador foi
treinado em inglês. ''' + ADDED_GUIDANCE + '''Continue respondendo ao cliente em português. Não trate a
classificação como certeza nem invente informações.
Use lookup_order_status quando o cliente informar uma referência de pedido (ex.: PED-001).
Use list_customer_orders quando o cliente pedir histórico ou lista dos próprios pedidos.
Use lookup_faq_by_category para políticas e dúvidas frequentes (entrega, reembolso, pagamento, pedido, conta).
Use lookup_refund_status para consultar o reembolso quando houver ID numérico; está disponível na API principal.
Não invente status, políticas ou dados que as ferramentas não retornarem.'''


async def main():
    load_dotenv()
    url = os.environ["ECOMSHIELD_API_URL"].rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Use somente uma API HTTP local com banco descartável")
    response = requests.post(url + "/auth/register", json={"username": "avaliacao_ptbr", "email": "avaliacao@example.com", "password": "TesteLocal123!"}, timeout=10)
    response.raise_for_status()
    response = requests.post(url + "/auth/token", data={"username": "avaliacao_ptbr", "password": "TesteLocal123!"}, timeout=10)
    response.raise_for_status()
    os.environ["ECOMSHIELD_API_TOKEN"] = response.json()["access_token"]
    set_tracing_disabled(True)
    spec = importlib.util.spec_from_file_location("customer_service_eval", "agents/customer_service_agent.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    @function_tool
    async def classify_customer_intent(payload: LegacyInput) -> str:
        """Classify a translated support message through the local API."""
        return module._call_api("POST", "/classify", json_body=payload.model_dump())[1]

    newer = copy.copy(module.choose_agent("classify-once"))
    newer.instructions = LEGACY_INSTRUCTIONS
    newer.tools = [classify_customer_intent]
    newer.instructions = newer.instructions.replace(EXCLUDE_GUIDANCE, "")
    if APPEND_GUIDANCE:
        newer.instructions = newer.instructions.replace(
            "Continue respondendo", APPEND_GUIDANCE + "Continue respondendo", 1
        )
    if ADDED_GUIDANCE not in newer.instructions:
        raise RuntimeError("Não foi possível reconstruir as instruções anteriores")
    older = copy.copy(newer)
    older.instructions = newer.instructions.replace(ADDED_GUIDANCE, "")
    rows = []
    for index, (message, expected) in enumerate(CASES, 1):
        row = {"text": message, "expected": expected}
        for label, agent in (("baseline", older), ("ajustado", newer)):
            try:
                result = await Runner.run(agent, message)
                value = json.loads(result.final_output)
                row[label] = {"intent": value.get("intent"), "probability": value.get("probability")}
            except Exception as exc:
                row[label] = {"error": type(exc).__name__}
        rows.append(row)
        print(f"{index}/{len(CASES)} concluído", flush=True)
    out = Path(os.environ.get("ECOMSHIELD_EVAL_OUTPUT", "output/tp5_atualizado/avaliacao_ptbr_exploratoria.json"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for label in ("baseline", "ajustado"):
        print(label, sum(row[label].get("intent") == row["expected"] for row in rows), "/", len(rows))
    print("Resultados:", out)


if __name__ == "__main__":
    asyncio.run(main())
