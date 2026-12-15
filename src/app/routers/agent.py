"""Chat do agente de atendimento para o painel web."""
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete
from sqlmodel import Session, select

from src.app.agent_service import AgentContext, answer
from src.app.auth import get_current_user
from src.app.config import settings
from src.app.database import get_session
from src.app.models import (
    AgentChatRequest,
    AgentChatResponse,
    AgentMessage,
    AgentMessageRead,
    User,
)
from src.app.rate_limiter import InMemoryRateLimiter

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/agent", tags=["Agente"])

HISTORY_LIMIT = 20
minute_limiter = InMemoryRateLimiter(settings.AGENT_MESSAGES_PER_MINUTE, 60)
day_limiter = InMemoryRateLimiter(settings.AGENT_MESSAGES_PER_DAY, 86_400)


def _recent_messages(session: Session, user_id: int, limit: int) -> list[AgentMessage]:
    rows = session.exec(
        select(AgentMessage)
        .where(AgentMessage.user_id == user_id)
        .order_by(AgentMessage.id.desc())
        .limit(limit)
    ).all()
    return list(reversed(rows))


@router.get("/messages", response_model=list[AgentMessageRead])
def list_messages(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return _recent_messages(session, current_user.id, 100)


@router.delete("/messages", status_code=status.HTTP_204_NO_CONTENT)
def clear_messages(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    session.execute(delete(AgentMessage).where(AgentMessage.user_id == current_user.id))
    session.commit()


@router.post("/chat", response_model=AgentChatResponse)
async def chat(
    payload: AgentChatRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    if not settings.agent_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agente indisponível: configure GEMINI_API_KEY ou OPENAI_API_KEY no servidor",
        )
    user_id = current_user.id
    minute_limiter.hit(str(user_id), "Muitas mensagens seguidas. Aguarde um minuto.")
    day_limiter.hit(str(user_id), "Limite diário de mensagens do agente atingido.")

    history = [
        {"role": row.role, "content": row.content}
        for row in _recent_messages(session, user_id, HISTORY_LIMIT)
    ]
    history.append({"role": "user", "content": payload.message})
    engine = session.get_bind()
    # Devolve a conexão ao pool enquanto o modelo responde.
    session.rollback()

    try:
        reply, tools = await answer(history, AgentContext(user_id=user_id, engine=engine))
    except Exception as exc:
        # Só o tipo do erro: a mensagem pode conter dados do cliente.
        logger.error("Falha no agente: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="O agente não conseguiu responder agora. Tente novamente.",
        ) from exc

    session.add(AgentMessage(user_id=user_id, role="user", content=payload.message))
    session.add(AgentMessage(user_id=user_id, role="assistant", content=reply))
    session.commit()
    return AgentChatResponse(reply=reply, tools=tools)
