"""Avaliação exploratória com dados fictícios; requer API local descartável.

Envia mensagens fictícias para a OpenAI e usa chamadas cobradas. Os rótulos
foram definidos pelo autor do teste e não constituem anotação independente.
"""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
from urllib.parse import urlparse

import requests
from agents import Runner, set_tracing_disabled
from dotenv import load_dotenv

GROUPS = {
    "track_order": ["Onde está o meu pedido?", "Quero acompanhar meu pedido número 45.", "Como verifico o andamento da minha compra?", "Em que etapa está meu pedido?", "Pode localizar a compra que fiz ontem?"],
    "delivery_time": ["Qual a previsão de entrega da minha compra?", "Em quantos dias o pacote deve chegar?", "Gostaria de saber a data prevista para receber meu pedido.", "Quanto tempo leva para receber a encomenda?", "Existe uma estimativa de quando chega meu produto?"],
    "shipping_costs": ["Qual é o preço do frete?", "Quanto pago pela entrega no meu CEP?", "O envio tem alguma taxa?", "Como calculo o custo de transporte?", "Preciso saber o valor do envio antes de comprar."],
    "request_refund": ["Quero meu dinheiro de volta.", "Como solicito reembolso da compra?", "Preciso pedir a devolução do valor pago.", "Gostaria de abrir um pedido de reembolso.", "Podem estornar o valor que paguei?"],
    "refund_status": ["Meu reembolso já foi processado?", "Qual o andamento do estorno solicitado?", "Em que etapa está meu pedido de reembolso?", "Ainda estou aguardando o estorno, qual o status?", "Quero consultar a situação da devolução do dinheiro."],
    "refund_policy": ["Qual é a política de reembolso da loja?", "Quais regras vocês adotam para devolver o dinheiro?", "Em quais condições posso receber reembolso?", "Existe prazo para pedir estorno?", "Quero conhecer as condições de reembolso."],
    "cancel_order": ["Quero cancelar o pedido que fiz.", "Como faço para desistir da compra antes do envio?", "Cancelem minha encomenda, por favor.", "Não quero mais a compra, posso cancelar?", "Preciso interromper um pedido recém-feito."],
    "change_order": ["Posso alterar meu pedido já realizado?", "Quero mudar os itens da compra que fiz.", "Preciso modificar a encomenda antes do envio.", "Como faço para editar meu pedido?", "Gostaria de mudar minha compra existente."],
    "return_product": ["Quero devolver o produto recebido.", "Como envio o item de volta para vocês?", "Preciso iniciar uma devolução de mercadoria.", "Gostaria de retornar o produto que comprei.", "Posso devolver esta compra?"],
    "exchange_product": ["Quero trocar o produto por outro.", "Como posso solicitar a troca de uma mercadoria?", "Preciso substituir o item comprado por outro modelo.", "Posso fazer uma troca do artigo recebido?", "Gostaria de trocar esta peça por um tamanho maior."],
    "wrong_item": ["Recebi um produto que não foi o que pedi.", "Veio uma caneca em vez da camiseta comprada.", "Mandaram o tamanho errado do meu pedido.", "O item entregue é diferente do que escolhi.", "A loja enviou uma cor diferente da comprada."],
    "damaged_delivery": ["O produto chegou quebrado na entrega.", "Minha encomenda veio danificada na caixa.", "Recebi o aparelho com a tela rachada.", "O item chegou partido pelo transporte.", "A mercadoria foi entregue avariada."],
    "missing_item": ["Faltou um produto dentro da encomenda.", "Recebi só um dos dois itens comprados.", "Uma peça do meu pedido não veio na caixa.", "Meu pacote chegou incompleto, está faltando um item.", "O acessório comprado não veio junto com o pedido."],
    "payment_issue": ["Meu cartão foi recusado no pagamento.", "Não consigo concluir o pagamento da compra.", "A cobrança falhou ao tentar pagar.", "O sistema apresenta erro quando tento pagar.", "Meu pagamento não está sendo aprovado."],
    "payment_methods": ["Quais formas de pagamento vocês aceitam?", "Posso pagar usando cartão de crédito?", "Quais meios posso usar para pagar?", "A loja aceita pagamento por boleto?", "Quero saber as opções disponíveis para pagamento."],
    "recover_password": ["Esqueci minha senha, como recupero?", "Preciso redefinir a senha da minha conta.", "Como faço para recuperar o acesso alterando minha senha?", "Não lembro minha senha para entrar.", "Onde solicito uma nova senha de acesso?"],
    "close_account": ["Como excluo minha conta?", "Quero encerrar meu cadastro na loja.", "Desejo apagar minha conta permanentemente.", "Podem fechar minha conta de usuário?", "Não quero mais a conta, como removê-la?"],
    "order_history": ["Mostre a lista das minhas compras anteriores.", "Como consulto o histórico de pedidos?", "Onde vejo os pedidos que fiz no passado?", "Quero consultar todas as minhas compras antigas.", "Preciso verificar meu histórico de compras."],
    "human_agent": ["Quero falar com um atendente humano.", "Pode me transferir para uma pessoa do suporte?", "Preciso conversar com alguém da equipe.", "Como entro em contato com um atendente?", "Prefiro que uma pessoa me ajude."],
    "request_invoice": ["Preciso da nota fiscal da minha compra.", "Como consigo uma segunda via da nota fiscal?", "Podem enviar a fatura do pedido?", "Quero solicitar o documento fiscal da compra.", "Onde obtenho minha nota fiscal?"],
}

EXPECTED_SIZE = 100
OUTPUT_PATH = Path(os.environ.get("ECOMSHIELD_EVAL_OUTPUT", "output/tp5_atualizado/avaliacao_ptbr_100.json"))


async def main():
    load_dotenv()
    url = os.environ["ECOMSHIELD_API_URL"].rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Use apenas API local e banco descartável")
    response = requests.post(url + "/auth/register", json={"username": "teste_cem", "email": "teste.cem@example.com", "password": "TesteLocal123!"}, timeout=10)
    response.raise_for_status()
    response = requests.post(url + "/auth/token", data={"username": "teste_cem", "password": "TesteLocal123!"}, timeout=10)
    response.raise_for_status()
    os.environ["ECOMSHIELD_API_TOKEN"] = response.json()["access_token"]
    set_tracing_disabled(True)
    spec = importlib.util.spec_from_file_location("customer_service_eval", "agents/customer_service_agent.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cases = [(label, text) for label, texts in GROUPS.items() for text in texts]
    assert len(cases) == EXPECTED_SIZE and len({text for _, text in cases}) == EXPECTED_SIZE
    semaphore = asyncio.Semaphore(4)
    rows = [None] * len(cases)
    completed = 0

    async def evaluate(index, label, text):
        nonlocal completed
        async with semaphore:
            row = {"mensagem": text, "esperado": label}
            try:
                result = await Runner.run(module.choose_agent("classify-once"), text)
                value = json.loads(result.final_output)
                row.update({"obtido": value.get("intent"), "metodo": value.get("method"), "erro": value.get("error"), "local_reference": value.get("local_reference")})
            except Exception as exc:
                row["erro"] = type(exc).__name__
            rows[index] = row
            completed += 1
            if completed % 10 == 0:
                print(f"{completed}/{len(cases)} concluídos", flush=True)

    await asyncio.gather(*(evaluate(i, label, text) for i, (label, text) in enumerate(cases)))
    out = OUTPUT_PATH
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"descricao": f"Teste exploratório com {len(cases)} frases fictícias", "resultados": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Correspondências:", sum(row.get("obtido") == row["esperado"] for row in rows), "/", len(cases))
    print("Falhas:", sum(bool(row.get("erro")) or not row.get("obtido") for row in rows))
    print("Arquivo:", out)


if __name__ == "__main__":
    asyncio.run(main())
