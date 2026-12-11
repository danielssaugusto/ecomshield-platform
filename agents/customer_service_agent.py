"""TP5 customer-service agent with persistent SQLite memory and typed tools."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from agents import Agent, ModelSettings, Runner, SQLiteSession, function_tool
from pydantic import BaseModel, Field

API_URL = os.getenv("ECOMSHIELD_API_URL", "http://127.0.0.1:8000")
API_TOKEN = os.getenv("ECOMSHIELD_API_TOKEN", "")
DEFAULT_DB = Path(os.getenv("ECOMSHIELD_AGENT_DB", "data/agent_memory.sqlite3"))


class IntentClassificationInput(BaseModel):
    """Input accepted by the classifier tool."""

    text: str = Field(min_length=1, max_length=2_000, description="Mensagem do cliente em português")


class OrderLookupInput(BaseModel):
    """Input for a customer-owned order lookup."""

    order_reference: str = Field(min_length=3, max_length=64, description="Referência do pedido do cliente")


class RefundLookupInput(BaseModel):
    """Input for a customer-owned refund lookup in the main API."""

    refund_id: int = Field(gt=0, description="Identificador numérico da solicitação de reembolso")


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {API_TOKEN}", "Content-Type": "application/json"}


def _api_error(response: requests.Response) -> str:
    return json.dumps({"error": "api_error", "status_code": response.status_code, "detail": response.text[:500]}, ensure_ascii=False)


@function_tool
async def classify_customer_intent(payload: IntentClassificationInput) -> str:
    """Classify a support message through the authenticated local FastAPI API."""
    if not API_TOKEN:
        return json.dumps({"error": "ECOMSHIELD_API_TOKEN não configurado"}, ensure_ascii=False)
    try:
        response = requests.post(f"{API_URL.rstrip('/')}/classify", headers=_headers(), json=payload.model_dump(), timeout=10)
        return response.text if response.ok else _api_error(response)
    except requests.RequestException as exc:
        return json.dumps({"error": "api_unavailable", "detail": str(exc)}, ensure_ascii=False)


@function_tool
async def lookup_order_status(payload: OrderLookupInput) -> str:
    """Look up the status of the authenticated customer's own order by reference."""
    if not API_TOKEN:
        return json.dumps({"error": "ECOMSHIELD_API_TOKEN não configurado"}, ensure_ascii=False)
    try:
        response = requests.get(f"{API_URL.rstrip('/')}/orders/{payload.order_reference}", headers=_headers(), timeout=10)
        return response.text if response.ok else _api_error(response)
    except requests.RequestException as exc:
        return json.dumps({"error": "api_unavailable", "detail": str(exc)}, ensure_ascii=False)


@function_tool
async def lookup_refund_status(payload: RefundLookupInput) -> str:
    """Look up a refund by its numeric ID through the main API."""
    if not API_TOKEN:
        return json.dumps({"error": "ECOMSHIELD_API_TOKEN não configurado"}, ensure_ascii=False)
    try:
        response = requests.get(f"{API_URL.rstrip('/')}/refunds/{payload.refund_id}", headers=_headers(), timeout=10)
        return response.text if response.ok else _api_error(response)
    except requests.RequestException as exc:
        return json.dumps({"error": "api_unavailable", "detail": str(exc)}, ensure_ascii=False)


INSTRUCTIONS = """Você atende clientes de e-commerce em português. Seja conciso e educado.
Use classify_customer_intent para entender pedidos de suporte. Use lookup_refund_status
somente quando o cliente fornecer o ID numérico da solicitação de reembolso.
Não invente status, políticas ou dados que as ferramentas não retornarem."""

default_agent = Agent(name="Atendente E-ComShield", instructions=INSTRUCTIONS, tools=[classify_customer_intent, lookup_refund_status])

# TP5(a): finishes with the first tool result, rather than requesting another
# prose turn after classification.
classification_once_agent = Agent(
    name="Classificador E-ComShield",
    instructions=INSTRUCTIONS,
    tools=[classify_customer_intent, lookup_refund_status],
    tool_use_behavior="stop_on_first_tool",
    model_settings=ModelSettings(tool_choice="classify_customer_intent"),
)

# TP5(b): the named tool_choice forces this specific tool.
forced_order_lookup_agent = Agent(
    name="Consulta de pedido E-ComShield",
    instructions=INSTRUCTIONS,
    tools=[classify_customer_intent, lookup_order_status],
    tool_use_behavior="stop_on_first_tool",
    model_settings=ModelSettings(tool_choice="lookup_order_status"),
)

forced_refund_lookup_agent = Agent(
    name="Consulta de reembolso E-ComShield",
    instructions=INSTRUCTIONS,
    tools=[classify_customer_intent, lookup_refund_status],
    tool_use_behavior="stop_on_first_tool",
    model_settings=ModelSettings(tool_choice="lookup_refund_status"),
)


def make_session(conversation_id: str, db_path: Path = DEFAULT_DB) -> SQLiteSession:
    """Reuse the same ID after process restarts to retain the conversation."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return SQLiteSession(conversation_id, db_path)


def choose_agent(mode: str) -> Agent:
    return {"default": default_agent, "classify-once": classification_once_agent, "force-order-lookup": forced_order_lookup_agent, "force-refund-lookup": forced_refund_lookup_agent}[mode]


async def main() -> None:
    parser = argparse.ArgumentParser(description="Demonstração do agente TP5")
    parser.add_argument("--conversation-id", default="tp5-demo-nathalia", help="ID persistente da conversa")
    parser.add_argument("--memory-db", type=Path, default=DEFAULT_DB, help="Arquivo SQLite de memória")
    parser.add_argument("--mode", choices=["default", "classify-once", "force-order-lookup", "force-refund-lookup"], default="default")
    parser.add_argument("message", nargs="?", default="Meu pedido PED-001 ainda não chegou. Pode verificar?")
    args = parser.parse_args()
    result = await Runner.run(choose_agent(args.mode), args.message, session=make_session(args.conversation_id, args.memory_db))
    print(result.final_output)


if __name__ == "__main__":
    asyncio.run(main())
