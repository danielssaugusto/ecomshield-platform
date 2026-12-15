"""Pedidos, FAQ e chat do agente na API principal, com banco isolado."""
import asyncio
import json
from unittest.mock import patch

import pytest
from agents.tool_context import ToolContext
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from src.app import agent_service
from src.app.auth import create_access_token
from src.app.config import settings
from src.app.database import get_session
from src.app.models import RefundRequest, User
from src.app.routers import agent as agent_router
from src.main import app


@pytest.fixture
def env(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        for name in ("ana", "bruno"):
            session.add(User(username=name, email=f"{name}@example.com", hashed_password="x"))
        session.commit()

    def override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = override
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    monkeypatch.setattr(settings, "AGENT_MODEL", None)
    agent_router.minute_limiter.reset()
    agent_router.day_limiter.reset()
    yield TestClient(app), engine
    app.dependency_overrides.clear()


def auth(name):
    return {"Authorization": f"Bearer {create_access_token({'sub': name})}"}


def call_tool(tool, engine, user_id, **kwargs):
    args = json.dumps(kwargs)
    context = ToolContext(
        context=agent_service.AgentContext(user_id=user_id, engine=engine),
        tool_name=tool.name, tool_call_id="t", tool_arguments=args,
    )
    return json.loads(asyncio.run(tool.on_invoke_tool(context, args)))


def test_orders_are_scoped_to_owner(env):
    client, _ = env
    order = {"reference": "PED-001", "description": "Teclado"}
    assert client.post("/orders", json=order, headers=auth("ana")).status_code == 201
    assert client.post("/orders", json=order, headers=auth("ana")).status_code == 409
    assert client.get("/orders/PED-001", headers=auth("ana")).json()["status"] == "created"
    assert client.get("/orders/PED-001", headers=auth("bruno")).status_code == 404
    assert client.get("/orders", headers=auth("bruno")).json() == []
    # A mesma referência em outra conta não revela que ela já existe.
    assert client.post("/orders", json=order, headers=auth("bruno")).status_code == 201


def test_new_routes_require_login(env):
    client, _ = env
    assert client.get("/orders").status_code == 401
    assert client.get("/faq?category=entrega").status_code == 401
    assert client.get("/agent/messages").status_code == 401
    assert client.post("/agent/chat", json={"message": "oi"}).status_code == 401


def test_faq_by_category(env):
    client, _ = env
    body = client.get("/faq?category=reembolso", headers=auth("ana")).json()
    assert "7 dias" in body["items"][0]["answer"]
    assert client.get("/faq?category=x", headers=auth("ana")).status_code == 422


def test_agent_tools_only_see_own_data(env):
    client, engine = env
    client.post("/orders", json={"reference": "PED-9", "description": "Mouse"}, headers=auth("ana"))
    with Session(engine) as session:
        session.add(RefundRequest(user_id=1, order_id="PED-9", reason="x", amount=10))
        session.commit()
    lookup = agent_service.lookup_order_status
    assert call_tool(lookup, engine, 1, order_reference="PED-9")["status"] == "created"
    assert "error" in call_tool(lookup, engine, 2, order_reference="PED-9")
    assert call_tool(agent_service.list_customer_refunds, engine, 1)[0]["status"] == "pending"
    assert call_tool(agent_service.list_customer_refunds, engine, 2) == []
    assert call_tool(agent_service.list_customer_orders, engine, 2) == []


def test_chat_remembers_and_isolates_history(env):
    client, _ = env
    seen = []

    async def fake(history, context):
        seen.append((history, context.user_id))
        return "Olá!", ["classify_customer_intent"]

    with patch.object(agent_router, "answer", fake):
        first = client.post("/agent/chat", json={"message": "Sou a Lúcia"}, headers=auth("ana"))
        client.post("/agent/chat", json={"message": "Qual é meu nome?"}, headers=auth("ana"))
        client.post("/agent/chat", json={"message": "Oi"}, headers=auth("bruno"))
    assert first.json() == {"reply": "Olá!", "tools": ["classify_customer_intent"]}
    assert [m["content"] for m in seen[1][0]] == ["Sou a Lúcia", "Olá!", "Qual é meu nome?"]
    assert seen[2] == ([{"role": "user", "content": "Oi"}], 2)
    assert client.delete("/agent/messages", headers=auth("ana")).status_code == 204
    assert client.get("/agent/messages", headers=auth("ana")).json() == []
    assert len(client.get("/agent/messages", headers=auth("bruno")).json()) == 2


def test_chat_failures_are_controlled(env, monkeypatch):
    client, _ = env

    async def broken(history, context):
        raise RuntimeError("segredo interno")

    with patch.object(agent_router, "answer", broken):
        response = client.post("/agent/chat", json={"message": "oi"}, headers=auth("ana"))
    assert response.status_code == 502 and "segredo" not in response.text
    assert client.get("/agent/messages", headers=auth("ana")).json() == []
    assert client.post("/agent/chat", json={"message": "  "}, headers=auth("ana")).status_code == 422
    assert settings.agent_model == "gpt-4.1-mini"
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "gemini-key")
    assert (settings.agent_key, settings.agent_model) == ("gemini-key", "gemini-3.1-flash-lite")
    agent_service._client.cache_clear()
    assert "generativelanguage.googleapis.com" in str(agent_service._client().base_url)
    agent_service._client.cache_clear()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", None)
    assert client.post("/agent/chat", json={"message": "oi"}, headers=auth("ana")).status_code == 503


def test_chat_is_rate_limited_per_user(env):
    client, _ = env

    async def fake(history, context):
        return "ok", []

    with patch.object(agent_router, "answer", fake):
        codes = [
            client.post("/agent/chat", json={"message": "oi"}, headers=auth("ana")).status_code
            for _ in range(settings.AGENT_MESSAGES_PER_MINUTE + 1)
        ]
        assert codes[-1] == 429 and set(codes[:-1]) == {200}
        assert client.post("/agent/chat", json={"message": "oi"}, headers=auth("bruno")).status_code == 200


def test_agent_intents_match_trained_model():
    values = agent_service._intent_schema().model_json_schema()["properties"]["intent"]["enum"]
    assert len(values) == 46 and "track_order" in values
