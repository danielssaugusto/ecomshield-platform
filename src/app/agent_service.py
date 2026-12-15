"""Agente de atendimento usado pelo painel web.

As ferramentas leem o banco direto e sempre filtram pelo usuário do token. O
modelo nunca informa quem é o cliente, então uma mensagem maliciosa não consegue
pedir dados de outra conta. Nenhuma ferramenta altera dados.
"""
import json
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from openai import AsyncOpenAI
from pydantic import BaseModel, create_model
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from agents import (
    Agent,
    ModelSettings,
    OpenAIProvider,
    RunConfig,
    RunContextWrapper,
    Runner,
    function_tool,
)
from src.app.config import settings
from src.app.intent_classifier import load_model
from src.app.models import Order, RefundRequest
from src.app.routers.faq import FAQ_BY_CATEGORY, FaqCategory

INSTRUCTIONS = """Você atende clientes de e-commerce em português. Seja conciso e educado.
Use classify_customer_intent para entender pedidos de suporte e envie o texto original do cliente.
Não trate a classificação como certeza; em caso de erro ou dúvida, peça esclarecimentos.
Use lookup_order_status quando o cliente informar a referência de um pedido (ex.: PED-001).
Use list_customer_orders para histórico ou lista de pedidos.
Use list_customer_refunds para o andamento dos reembolsos do cliente.
Use lookup_faq_by_category para políticas e dúvidas (entrega, reembolso, pagamento, pedido, conta).
Os status created e pending significam, respectivamente, criado e pendente.
Você só consulta: não cancela, altera nem aprova nada. Reembolsos são abertos na aba Reembolsos do painel.
Não invente status, políticas ou dados que as ferramentas não retornarem.
Responda em texto simples, sem Markdown."""


@dataclass(frozen=True)
class AgentContext:
    user_id: int
    engine: Engine


# O Gemini aceita a biblioteca da OpenAI por este endereço, via Chat Completions.
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


@lru_cache(maxsize=1)
def _client() -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=settings.agent_key,
        base_url=GEMINI_BASE_URL if settings.GEMINI_API_KEY else None,
        timeout=30.0,
        max_retries=1,
    )


@lru_cache(maxsize=1)
def _intent_schema() -> type[BaseModel]:
    """Saída restrita às mesmas 46 intenções do modelo treinado."""
    labels = tuple(str(label) for label in load_model().classes_)
    return create_model("IntentClassification", intent=(Literal[labels], ...))


def _json(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _order(order: Order) -> dict:
    return order.model_dump(include={"reference", "description", "status", "created_at"})


@function_tool
async def classify_customer_intent(text: str) -> str:
    """Classifica a intenção da mensagem original do cliente."""
    try:
        result = await _client().chat.completions.parse(
            model=settings.agent_model,
            messages=[{"role": "system", "content": (
                "Classifique a intenção principal da mensagem de atendimento de e-commerce. "
                "Use a intenção expressa, sem inventar fatos. Para acompanhar uma compra "
                "específica, prefira track_order; para a lista de compras, order_history. "
                "Para desistir de um pedido, prefira cancel_order; para mudar detalhes, change_order."
            )}, {"role": "user", "content": text[:2_000]}],
            response_format=_intent_schema(),
        )
        return _json({"intent": result.choices[0].message.parsed.intent})
    except Exception:
        return _json({"error": "classificador_indisponivel"})


@function_tool
async def lookup_order_status(ctx: RunContextWrapper[AgentContext], order_reference: str) -> str:
    """Consulta um pedido do próprio cliente pela referência."""
    with Session(ctx.context.engine) as session:
        order = session.exec(
            select(Order).where(
                Order.user_id == ctx.context.user_id, Order.reference == order_reference
            )
        ).first()
        return _json(_order(order) if order else {"error": "pedido_nao_encontrado"})


@function_tool
async def list_customer_orders(ctx: RunContextWrapper[AgentContext]) -> str:
    """Lista os pedidos mais recentes do próprio cliente."""
    with Session(ctx.context.engine) as session:
        orders = session.exec(
            select(Order)
            .where(Order.user_id == ctx.context.user_id)
            .order_by(Order.id.desc())
            .limit(10)
        ).all()
        return _json([_order(order) for order in orders])


@function_tool
async def list_customer_refunds(ctx: RunContextWrapper[AgentContext]) -> str:
    """Lista os reembolsos mais recentes do próprio cliente, com o status de cada um."""
    with Session(ctx.context.engine) as session:
        refunds = session.exec(
            select(RefundRequest)
            .where(RefundRequest.user_id == ctx.context.user_id)
            .order_by(RefundRequest.id.desc())
            .limit(10)
        ).all()
        return _json(
            [
                {
                    "id": refund.id,
                    "order_id": refund.order_id,
                    "amount": refund.amount,
                    "status": refund.status.value,
                    "updated_at": refund.updated_at,
                }
                for refund in refunds
            ]
        )


@function_tool
async def lookup_faq_by_category(category: FaqCategory) -> str:
    """Consulta as políticas oficiais da loja por categoria."""
    return _json(FAQ_BY_CATEGORY[category])


customer_agent = Agent[AgentContext](
    name="Atendente E-ComShield",
    instructions=INSTRUCTIONS,
    tools=[
        classify_customer_intent,
        lookup_order_status,
        list_customer_orders,
        list_customer_refunds,
        lookup_faq_by_category,
    ],
    model_settings=ModelSettings(max_tokens=2_000),
)


async def answer(history: list[dict], context: AgentContext) -> tuple[str, list[str]]:
    """Executa uma rodada e devolve a resposta e as ferramentas usadas."""
    result = await Runner.run(
        customer_agent,
        history,
        context=context,
        max_turns=6,
        run_config=RunConfig(
            model=settings.agent_model,
            model_provider=OpenAIProvider(
                openai_client=_client(), use_responses=not settings.GEMINI_API_KEY
            ),
            tracing_disabled=True,
        ),
    )
    tools = [
        item.raw_item.name
        for item in result.new_items
        if item.type == "tool_call_item" and getattr(item.raw_item, "name", None)
    ]
    return str(result.final_output), tools
