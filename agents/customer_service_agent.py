"""TP5 customer-service agent with persistent SQLite memory, typed tools, and tool controls."""

import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import Literal

import requests
from dotenv import load_dotenv
from openai import AsyncOpenAI
from pydantic import BaseModel, Field

REPO_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(REPO_ROOT / ".env")

from agents import Agent, ModelSettings, Runner, SQLiteSession, function_tool

API_URL = os.getenv("ECOMSHIELD_API_URL", "http://127.0.0.1:8000")
API_TOKEN = os.getenv("ECOMSHIELD_API_TOKEN", "")


def _resolve_db_path(raw_path: str | Path) -> Path:
    path = Path(raw_path)
    return path if path.is_absolute() else REPO_ROOT / path


DEFAULT_DB = _resolve_db_path(os.getenv("ECOMSHIELD_AGENT_DB", "data/agent_memory.sqlite3"))


class IntentClassificationInput(BaseModel):
    """Input accepted by the classifier tool."""

    text: str = Field(min_length=1, max_length=2_000, description="Mensagem original do cliente, em português ou inglês")


class MultilingualClassification(BaseModel):
    intent: Literal[
        "add_product", "availability", "availability_in_store", "availability_online",
        "cancel_order", "change_account", "change_order", "close_account", "customer_service",
        "damaged_delivery", "delivery_issue", "delivery_time", "exchange_product",
        "exchange_product_in_store", "human_agent", "missing_item", "open_account", "order_history",
        "pay", "payment_issue", "payment_methods", "product_information", "product_issue",
        "recover_password", "refund_policy", "refund_status", "remove_product", "request_invoice",
        "request_refund", "request_right_to_rectification", "return_policy", "return_product",
        "return_product_in_store", "return_product_online", "sales_period", "shipping_costs",
        "store_location", "store_opening_hours", "submit_feedback", "submit_product_feedback",
        "submit_product_idea", "technical_issue", "track_delivery", "track_order", "use_app", "wrong_item",
    ]


class OrderLookupInput(BaseModel):
    """Input for a customer-owned order lookup."""

    order_reference: str = Field(
        min_length=3,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="Referência do pedido do cliente (apenas letras, números, hífen ou sublinhado)",
    )


class RefundLookupInput(BaseModel):
    """Input for a customer-owned refund lookup in the main API."""

    refund_id: int = Field(gt=0, description="Identificador numérico da solicitação de reembolso")


class OrderHistoryInput(BaseModel):
    """Input for listing recent authenticated customer orders."""

    limit: int = Field(ge=1, le=50, description="Quantidade máxima de pedidos recentes a retornar (1 a 50)")


class FaqLookupInput(BaseModel):
    """Input for retrieving customer-service FAQ entries by category."""

    category: Literal["entrega", "reembolso", "pagamento", "pedido", "conta"] = Field(
        description="Categoria de dúvida do cliente",
    )


def _current_api_url() -> str:
    return (API_URL or os.getenv("ECOMSHIELD_API_URL", "http://127.0.0.1:8000")).rstrip("/")


def _current_api_token() -> str:
    return API_TOKEN or os.getenv("ECOMSHIELD_API_TOKEN", "")


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _api_error(response: requests.Response) -> str:
    return json.dumps(
        {"error": "api_error", "status_code": response.status_code, "detail": response.text[:500]},
        ensure_ascii=False,
    )


def _call_api(
    method: str,
    path: str,
    *,
    json_body: dict[str, object] | None = None,
    params: dict[str, str] | None = None,
) -> tuple[bool, str]:
    token = _current_api_token()
    if not token:
        return False, json.dumps({"error": "ECOMSHIELD_API_TOKEN não configurado"}, ensure_ascii=False)
    try:
        response = requests.request(
            method=method,
            url=f"{_current_api_url()}{path}",
            headers=_headers(token),
            json=json_body,
            params=params,
            timeout=10,
        )
        if response.ok:
            return True, response.text
        return False, _api_error(response)
    except requests.RequestException as exc:
        return False, json.dumps({"error": "api_unavailable", "detail": str(exc)}, ensure_ascii=False)


async def _classify_multilingual(text: str) -> str:
    result = await AsyncOpenAI(timeout=20.0, max_retries=1).responses.parse(
        model="gpt-4.1-mini",
        instructions=(
            "Classifique a intenção principal da mensagem de atendimento de e-commerce em português. "
            "Escolha exatamente um dos rótulos disponíveis no schema. "
            "Use a intenção expressa, sem inventar fatos. "
            "Distinga perguntas de prazo de rastreamento, status de reembolso de política, "
            "histórico de pedidos de alterações e item errado de item danificado. "
            "Para localizar ou acompanhar uma compra específica e recente, prefira track_order; "
            "use order_history para consultar compras anteriores como lista ou histórico. "
            "Se o cliente quiser interromper ou desistir de um pedido, prefira cancel_order; "
            "use change_order quando quiser modificar detalhes sem cancelar. "
            "Essas expressões podem ser ambíguas: não suponha que a ação foi autorizada ou concluída."
        ),
        input=text,
        text_format=MultilingualClassification,
    )
    if result.output_parsed is None:
        raise ValueError("Resposta estruturada indisponível")
    return result.output_parsed.intent


@function_tool
async def classify_customer_intent(payload: IntentClassificationInput) -> str:
    """Classify a support message using the local API and a multilingual model."""
    ok, body = _call_api("POST", "/classify", json_body=payload.model_dump())
    if not ok:
        return body
    try:
        local_reference = json.loads(body)
    except (TypeError, json.JSONDecodeError):
        return json.dumps({"error": "invalid_classifier_response"})
    try:
        intent = await _classify_multilingual(payload.text)
    except Exception:
        # Never silently present the English-trained model's output as a PT-BR result.
        return json.dumps({"error": "multilingual_classifier_unavailable", "local_reference": local_reference}, ensure_ascii=False)
    return json.dumps({"intent": intent, "method": "openai_multilingual", "local_reference": local_reference}, ensure_ascii=False)


@function_tool
async def lookup_order_status(payload: OrderLookupInput) -> str:
    """Look up the status of the authenticated customer's own order by reference."""
    _, body = _call_api("GET", f"/orders/{payload.order_reference}")
    return body


@function_tool
async def lookup_refund_status(payload: RefundLookupInput) -> str:
    """Look up a refund by its numeric ID through the main API."""
    _, body = _call_api("GET", f"/refunds/{payload.refund_id}")
    return body


@function_tool
async def list_customer_orders(payload: OrderHistoryInput) -> str:
    """List recent orders owned by the authenticated customer."""
    ok, body = _call_api("GET", "/orders")
    if not ok:
        return body
    try:
        orders = json.loads(body)
        if isinstance(orders, list):
            return json.dumps(orders[: payload.limit], ensure_ascii=False)
    except json.JSONDecodeError:
        pass
    return body


@function_tool
async def lookup_faq_by_category(payload: FaqLookupInput) -> str:
    """Retrieve official customer-service FAQ entries for a specific category."""
    _, body = _call_api("GET", "/faq", params={"category": payload.category})
    return body


ALL_TOOLS = [
    classify_customer_intent,
    lookup_order_status,
    list_customer_orders,
    lookup_faq_by_category,
    lookup_refund_status,
]

INSTRUCTIONS = """Você atende clientes de e-commerce em português. Seja conciso e educado.
Use classify_customer_intent para classificar pedidos de suporte. Envie o texto
original do cliente, sem traduzi-lo ou alterar sua intenção. A ferramenta usa
um classificador multilíngue e mostra a saída do modelo local apenas como
referência. Não trate a classificação como certeza; se a ferramenta retornar
erro ou houver dúvida, peça esclarecimentos ou ofereça atendimento humano.
Continue respondendo ao cliente em português.
Use lookup_order_status quando o cliente informar uma referência de pedido (ex.: PED-001).
Use list_customer_orders quando o cliente pedir histórico ou lista dos próprios pedidos.
Use lookup_faq_by_category para políticas e dúvidas frequentes (entrega, reembolso, pagamento, pedido, conta).
Use lookup_refund_status para consultar o reembolso quando houver ID numérico; está disponível na API principal.
Não invente status, políticas ou dados que as ferramentas não retornarem."""

# Padrão: modelo decide ferramentas automaticamente e produz resposta final em texto.
default_agent = Agent(
    name="Atendente E-ComShield",
    instructions=INSTRUCTIONS,
    tools=ALL_TOOLS,
    tool_use_behavior="run_llm_again",
)

# Apenas stop_on_first_tool (sem tool_choice forçado): se chamar ferramenta, encerra nela.
stop_on_first_tool_agent = Agent(
    name="Atendente Parada Rápida E-ComShield",
    instructions=INSTRUCTIONS,
    tools=ALL_TOOLS,
    tool_use_behavior="stop_on_first_tool",
)

# TP5(a): força a ferramenta de classificação e encerra o ciclo automaticamente no retorno dela.
classification_once_agent = Agent(
    name="Classificador E-ComShield",
    instructions=INSTRUCTIONS,
    tools=ALL_TOOLS,
    tool_use_behavior="stop_on_first_tool",
    model_settings=ModelSettings(tool_choice="classify_customer_intent"),
)

# TP5(b) sem stop_on_first_tool: força classify_customer_intent e depois gera resposta em linguagem natural.
forced_classification_agent = Agent(
    name="Classificador com Resposta E-ComShield",
    instructions=INSTRUCTIONS,
    tools=ALL_TOOLS,
    tool_use_behavior="run_llm_again",
    model_settings=ModelSettings(tool_choice="classify_customer_intent"),
)

# TP5(b) sem stop_on_first_tool: força lookup_order_status e depois gera resposta em linguagem natural.
forced_order_lookup_agent = Agent(
    name="Consulta de Pedido E-ComShield",
    instructions=INSTRUCTIONS,
    tools=ALL_TOOLS,
    tool_use_behavior="run_llm_again",
    model_settings=ModelSettings(tool_choice="lookup_order_status"),
)

forced_refund_lookup_agent = Agent(
    name="Consulta de reembolso E-ComShield",
    instructions=INSTRUCTIONS,
    tools=ALL_TOOLS,
    tool_use_behavior="stop_on_first_tool",
    model_settings=ModelSettings(tool_choice="lookup_refund_status"),
)

# TP5(b) sem stop_on_first_tool: força lookup_faq_by_category e depois gera resposta em linguagem natural.
forced_faq_agent = Agent(
    name="Consulta de FAQ E-ComShield",
    instructions=INSTRUCTIONS,
    tools=ALL_TOOLS,
    tool_use_behavior="run_llm_again",
    model_settings=ModelSettings(tool_choice="lookup_faq_by_category"),
)

AGENTS_BY_MODE: dict[str, Agent] = {
    "default": default_agent,
    "stop-first": stop_on_first_tool_agent,
    "classify-once": classification_once_agent,
    "force-classify": forced_classification_agent,
    "force-order-lookup": forced_order_lookup_agent,
    "force-faq": forced_faq_agent,
    "force-refund-lookup": forced_refund_lookup_agent,
}


def make_session(conversation_id: str, db_path: Path = DEFAULT_DB) -> SQLiteSession:
    """Reuse the same ID after process restarts to retain the conversation."""
    resolved = _resolve_db_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    return SQLiteSession(conversation_id, resolved)


def choose_agent(mode: str) -> Agent:
    return AGENTS_BY_MODE[mode]


def _extract_called_tools(result) -> list[str]:
    names: list[str] = []
    for item in getattr(result, "new_items", []):
        raw = getattr(item, "raw_item", None)
        if getattr(item, "type", "") == "tool_call_item" and raw is not None:
            tool_name = getattr(raw, "name", None)
            if tool_name:
                names.append(str(tool_name))
    return names


async def show_history(conversation_id: str, db_path: Path) -> None:
    session = make_session(conversation_id, db_path)
    items = await session.get_items()
    print(f"Sessão '{conversation_id}' ({len(items)} item(ns) armazenado(s) em {_resolve_db_path(db_path)}):")
    for idx, item in enumerate(items, start=1):
        role = item.get("role") or item.get("type", "item")
        content = item.get("content") or item.get("output") or item.get("name") or ""
        print(f"  {idx}. [{role}] {str(content)[:200]}")


async def interactive_chat(mode: str, conversation_id: str, db_path: Path) -> None:
    session = make_session(conversation_id, db_path)
    prior_items = await session.get_items()
    agent = choose_agent(mode)
    print(
        f"Modo '{mode}' | Sessão '{conversation_id}' | "
        f"Histórico carregado: {len(prior_items)} item(ns). Digite 'sair' para encerrar."
    )
    while True:
        try:
            user_text = input("Você: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nEncerrando sessão.")
            break
        if not user_text:
            continue
        if user_text.lower() in {"sair", "exit", "quit"}:
            print("Sessão encerrada. Reabra com o mesmo --conversation-id para continuar.")
            break
        result = await Runner.run(agent, user_text, session=session)
        print(f"Agente: {result.final_output}")


async def compare_behaviors(message: str, db_path: Path) -> None:
    modes_to_compare = ["default", "stop-first", "classify-once", "force-classify"]
    for idx, mode in enumerate(modes_to_compare, start=1):
        temp_session = make_session(f"compare-{mode}-{idx}", db_path)
        await temp_session.clear_session()
        result = await Runner.run(choose_agent(mode), message, session=temp_session)
        tools_called = _extract_called_tools(result)
        print(f"\n=== Modo: {mode} ===")
        print(f"tool_use_behavior: {choose_agent(mode).tool_use_behavior}")
        print(f"tool_choice: {choose_agent(mode).model_settings.tool_choice}")
        print(f"Chamadas ao LLM: {len(result.raw_responses)} | Ferramentas: {tools_called or ['nenhuma']}")
        print(f"Saída final: {result.final_output}")


async def main() -> None:
    parser = argparse.ArgumentParser(description="Demonstração do agente TP5")
    parser.add_argument("--conversation-id", default="tp5-demo-nathalia", help="ID persistente da conversa")
    parser.add_argument("--memory-db", type=Path, default=DEFAULT_DB, help="Arquivo SQLite de memória")
    parser.add_argument(
        "--mode",
        choices=list(AGENTS_BY_MODE.keys()),
        default="default",
        help="Configuração de tool_use_behavior e tool_choice",
    )
    parser.add_argument("--interactive", "-i", action="store_true", help="Inicia chat interativo persistente")
    parser.add_argument("--show-history", action="store_true", help="Exibe o histórico salvo no SQLiteSession")
    parser.add_argument(
        "--compare-behaviors",
        action="store_true",
        help="Compara default, stop-first, classify-once e force-classify para a mesma mensagem",
    )
    parser.add_argument("message", nargs="?", default="Meu pedido PED-001 ainda não chegou. Pode verificar?")
    args = parser.parse_args()

    if args.show_history:
        await show_history(args.conversation_id, args.memory_db)
        return
    if args.compare_behaviors:
        await compare_behaviors(args.message, args.memory_db)
        return
    if args.interactive:
        await interactive_chat(args.mode, args.conversation_id, args.memory_db)
        return

    result = await Runner.run(
        choose_agent(args.mode),
        args.message,
        session=make_session(args.conversation_id, args.memory_db),
    )
    print(result.final_output)


if __name__ == "__main__":
    asyncio.run(main())
