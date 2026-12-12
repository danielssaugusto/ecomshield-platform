"""Tests for the TP5 customer-service agent: SQLiteSession, Pydantic tools, and tool controls."""
import asyncio
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import get_args

import pytest
import requests
from agents.models.interface import Model
from agents.tool_context import ToolContext
from agents.usage import Usage
from fastapi.testclient import TestClient
from openai.types.responses import (
    ResponseFunctionToolCall,
    ResponseOutputMessage,
    ResponseOutputText,
)
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from agents import ModelResponse, Runner, SQLiteSession, set_tracing_disabled

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ecomshield.db import models as _models  # noqa: F401
from ecomshield.db.database import Base, get_db
from ecomshield.main import app as ecomshield_app


def _load_agent_module():
    spec = importlib.util.spec_from_file_location(
        "customer_service_agent",
        REPO_ROOT / "agents" / "customer_service_agent.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


agent_mod = _load_agent_module()
set_tracing_disabled(True)


class ScriptedModel(Model):
    """Deterministic Model double for testing Runner.run, SQLiteSession, and tool controls."""

    def __init__(self, handler):
        self.handler = handler
        self.calls: list[dict] = []

    async def get_response(
        self,
        system_instructions,
        input,
        model_settings,
        tools,
        output_schema,
        handoffs,
        tracing,
        *,
        previous_response_id,
        conversation_id,
        prompt,
    ):
        call_index = len(self.calls)
        self.calls.append(
            {
                "input": input,
                "tool_choice": model_settings.tool_choice,
                "tools": [t.name for t in tools],
            }
        )
        output = self.handler(call_index, input, model_settings)
        return ModelResponse(output=output, usage=Usage(), response_id=f"resp_{call_index}")

    def stream_response(self, *args, **kwargs):
        raise NotImplementedError


def _text_msg(text: str, msg_id: str = "msg_1") -> ResponseOutputMessage:
    return ResponseOutputMessage(
        id=msg_id,
        type="message",
        role="assistant",
        status="completed",
        content=[ResponseOutputText(type="output_text", text=text, annotations=[])],
    )


def _tool_call(name: str, arguments: dict, call_id: str = "call_1") -> ResponseFunctionToolCall:
    return ResponseFunctionToolCall(
        id=f"fc_{call_id}",
        call_id=call_id,
        type="function_call",
        name=name,
        arguments=json.dumps({"payload": arguments}, ensure_ascii=False),
    )


@pytest.fixture(name="wired_api")
def wired_api_fixture(monkeypatch):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    ecomshield_app.dependency_overrides[get_db] = override_get_db
    with TestClient(ecomshield_app) as client:
        client.post("/auth/register", json={"email": "cliente@example.com", "password": "SenhaForte123!"})
        tok_resp = client.post(
            "/auth/token",
            data={"username": "cliente@example.com", "password": "SenhaForte123!"},
        )
        token = tok_resp.json()["access_token"]
        client.post(
            "/orders",
            headers={"Authorization": f"Bearer {token}"},
            json={"reference": "PED-001", "description": "Fone Bluetooth"},
        )

        def fake_requests_request(method, url, headers=None, json=None, params=None, timeout=10):
            path = "/" + url.split("://", 1)[-1].split("/", 1)[-1]
            resp = client.request(method, path, headers=headers, json=json, params=params)
            return SimpleNamespace(ok=resp.is_success, status_code=resp.status_code, text=resp.text)

        monkeypatch.setattr(agent_mod.requests, "request", fake_requests_request)
        monkeypatch.setattr(agent_mod, "API_TOKEN", token)
        async def fake_multilingual(text):
            return "request_refund"
        monkeypatch.setattr(agent_mod, "_classify_multilingual", fake_multilingual)
        yield client
    ecomshield_app.dependency_overrides.clear()


def test_pydantic_tool_input_validation():
    assert agent_mod.IntentClassificationInput(text="Meu pedido atrasou").text == "Meu pedido atrasou"
    with pytest.raises(ValidationError):
        agent_mod.IntentClassificationInput(text="")

    assert agent_mod.OrderLookupInput(order_reference="PED-001").order_reference == "PED-001"
    with pytest.raises(ValidationError):
        agent_mod.OrderLookupInput(order_reference="../etc/passwd")

    assert agent_mod.OrderHistoryInput(limit=5).limit == 5
    with pytest.raises(ValidationError):
        agent_mod.OrderHistoryInput(limit=0)

    assert agent_mod.FaqLookupInput(category="entrega").category == "entrega"
    with pytest.raises(ValidationError):
        agent_mod.FaqLookupInput(category="desconhecida")


def test_multilingual_taxonomy_matches_local_model():
    import joblib

    path = REPO_ROOT / "models" / "bitext_intent_tfidf_logreg.joblib"
    if not path.exists():
        pytest.skip("Artefato do classificador local não disponível")
    model = joblib.load(path)
    assert set(get_args(agent_mod.MultilingualClassification.model_fields["intent"].annotation)) == set(model.classes_)


def test_function_tools_call_fastapi_via_requests(wired_api):
    async def run_tools():
        args_classify = json.dumps({"payload": {"text": "I want a refund"}})
        ctx_classify = ToolContext(
            context=None,
            usage=Usage(),
            tool_name="classify_customer_intent",
            tool_call_id="c1",
            tool_arguments=args_classify,
        )
        out_classify = await agent_mod.classify_customer_intent.on_invoke_tool(ctx_classify, args_classify)
        result = json.loads(out_classify)
        assert result["intent"] == "request_refund"
        assert result["method"] == "openai_multilingual"
        assert "intent" in result["local_reference"]

        args_order = json.dumps({"payload": {"order_reference": "PED-001"}})
        ctx_order = ToolContext(
            context=None,
            usage=Usage(),
            tool_name="lookup_order_status",
            tool_call_id="c2",
            tool_arguments=args_order,
        )
        out_order = await agent_mod.lookup_order_status.on_invoke_tool(ctx_order, args_order)
        assert json.loads(out_order)["reference"] == "PED-001"

        args_list = json.dumps({"payload": {"limit": 5}})
        ctx_list = ToolContext(
            context=None,
            usage=Usage(),
            tool_name="list_customer_orders",
            tool_call_id="c3",
            tool_arguments=args_list,
        )
        out_list = await agent_mod.list_customer_orders.on_invoke_tool(ctx_list, args_list)
        orders = json.loads(out_list)
        assert len(orders) == 1 and orders[0]["reference"] == "PED-001"

        args_faq = json.dumps({"payload": {"category": "reembolso"}})
        ctx_faq = ToolContext(
            context=None,
            usage=Usage(),
            tool_name="lookup_faq_by_category",
            tool_call_id="c4",
            tool_arguments=args_faq,
        )
        out_faq = await agent_mod.lookup_faq_by_category.on_invoke_tool(ctx_faq, args_faq)
        faq = json.loads(out_faq)
        assert faq["category"] == "reembolso" and len(faq["items"]) >= 1

    asyncio.run(run_tools())


def test_multilingual_failure_does_not_silently_use_english_model(wired_api, monkeypatch):
    async def unavailable(text):
        raise RuntimeError("offline")

    monkeypatch.setattr(agent_mod, "_classify_multilingual", unavailable)
    args = json.dumps({"payload": {"text": "Quero reembolso"}})
    context = ToolContext(context=None, usage=Usage(), tool_name="classify_customer_intent", tool_call_id="offline", tool_arguments=args)
    response = json.loads(asyncio.run(agent_mod.classify_customer_intent.on_invoke_tool(context, args)))
    assert response["error"] == "multilingual_classifier_unavailable"
    assert "intent" not in response
    assert "intent" in response["local_reference"]


def test_tool_error_handling_without_token_or_network(monkeypatch):
    monkeypatch.setattr(agent_mod, "API_TOKEN", "")
    monkeypatch.delenv("ECOMSHIELD_API_TOKEN", raising=False)
    ok, body = agent_mod._call_api("GET", "/faq", params={"category": "entrega"})
    assert not ok
    assert "ECOMSHIELD_API_TOKEN" in body

    monkeypatch.setattr(agent_mod, "API_TOKEN", "fake-jwt")

    def boom(*args, **kwargs):
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr(agent_mod.requests, "request", boom)
    ok2, body2 = agent_mod._call_api("GET", "/faq", params={"category": "entrega"})
    assert not ok2
    assert json.loads(body2)["error"] == "api_unavailable"


def test_sqlite_session_persists_across_reopened_instances(tmp_path):
    db_file = tmp_path / "memory.sqlite3"

    def model_handler(call_index, input_items, model_settings):
        user_texts = [
            item.get("content", "")
            for item in input_items
            if isinstance(item, dict) and item.get("role") == "user"
        ]
        if any("Lúcia" in str(t) for t in user_texts) and any("Qual é meu nome" in str(t) for t in user_texts):
            return [_text_msg("Seu nome é Lúcia.")]
        if any("Lúcia" in str(t) for t in user_texts):
            return [_text_msg("Prazer, Lúcia!")]
        return [_text_msg("Não sei seu nome ainda.")]

    async def run_two_processes():
        # Simulated execution 1
        session_run_1 = agent_mod.make_session("conv-lucia", db_file)
        model_1 = ScriptedModel(model_handler)
        agent_1 = agent_mod.default_agent.clone(model=model_1)
        res_1 = await Runner.run(agent_1, "Meu nome é Lúcia.", session=session_run_1)
        assert "Lúcia" in res_1.final_output

        # Simulated close & reopen: new SQLiteSession object pointing to the same file and ID
        session_run_2 = SQLiteSession("conv-lucia", db_file)
        model_2 = ScriptedModel(model_handler)
        agent_2 = agent_mod.default_agent.clone(model=model_2)
        res_2 = await Runner.run(agent_2, "Qual é meu nome?", session=session_run_2)
        assert res_2.final_output == "Seu nome é Lúcia."

        # Different conversation ID must remain isolated
        session_other = SQLiteSession("conv-outro", db_file)
        model_3 = ScriptedModel(model_handler)
        agent_3 = agent_mod.default_agent.clone(model=model_3)
        res_3 = await Runner.run(agent_3, "Qual é meu nome?", session=session_other)
        assert res_3.final_output == "Não sei seu nome ainda."

    asyncio.run(run_two_processes())


def test_tool_use_behavior_and_tool_choice_configurations(wired_api):
    # Static config checks for all modes
    assert agent_mod.default_agent.tool_use_behavior == "run_llm_again"
    assert agent_mod.default_agent.model_settings.tool_choice is None

    assert agent_mod.stop_on_first_tool_agent.tool_use_behavior == "stop_on_first_tool"
    assert agent_mod.stop_on_first_tool_agent.model_settings.tool_choice is None

    assert agent_mod.classification_once_agent.tool_use_behavior == "stop_on_first_tool"
    assert agent_mod.classification_once_agent.model_settings.tool_choice == "classify_customer_intent"

    assert agent_mod.forced_classification_agent.tool_use_behavior == "run_llm_again"
    assert agent_mod.forced_classification_agent.model_settings.tool_choice == "classify_customer_intent"

    assert agent_mod.forced_order_lookup_agent.tool_use_behavior == "run_llm_again"
    assert agent_mod.forced_order_lookup_agent.model_settings.tool_choice == "lookup_order_status"

    assert agent_mod.forced_faq_agent.tool_use_behavior == "run_llm_again"
    assert agent_mod.forced_faq_agent.model_settings.tool_choice == "lookup_faq_by_category"

    # (a) stop_on_first_tool terminates after 1 LLM call with raw tool JSON
    def classify_handler(call_index, input_items, model_settings):
        if call_index == 0:
            return [_tool_call("classify_customer_intent", {"text": "Quero reembolso"})]
        return [_text_msg("Resposta em texto que não deve ocorrer em stop_on_first_tool.")]

    async def verify_modes():
        m_stop = ScriptedModel(classify_handler)
        res_stop = await Runner.run(
            agent_mod.classification_once_agent.clone(model=m_stop),
            "Quero reembolso",
        )
        assert len(res_stop.raw_responses) == 1
        assert m_stop.calls[0]["tool_choice"] == "classify_customer_intent"
        assert "intent" in json.loads(res_stop.final_output)

        # (b) forced tool_choice with run_llm_again forces tool on turn 1, resets tool_choice on turn 2
        m_force = ScriptedModel(classify_handler)
        res_force = await Runner.run(
            agent_mod.forced_classification_agent.clone(model=m_force),
            "Olá!",
        )
        assert len(res_force.raw_responses) == 2
        assert m_force.calls[0]["tool_choice"] == "classify_customer_intent"
        assert m_force.calls[1]["tool_choice"] is None
        assert "Resposta em texto" in res_force.final_output

        # Forced FAQ tool executes real FastAPI /faq endpoint and returns natural-language turn
        def faq_handler(call_index, input_items, model_settings):
            if call_index == 0:
                return [_tool_call("lookup_faq_by_category", {"category": "entrega"})]
            tool_outputs = [
                item.get("output", "")
                for item in input_items
                if isinstance(item, dict) and item.get("type") == "function_call_output"
            ]
            assert any("prazo padrão" in out for out in tool_outputs)
            return [_text_msg("O prazo padrão é de 3 a 10 dias úteis.")]

        m_faq = ScriptedModel(faq_handler)
        res_faq = await Runner.run(
            agent_mod.forced_faq_agent.clone(model=m_faq),
            "Qual o prazo de entrega?",
        )
        assert len(res_faq.raw_responses) == 2
        assert m_faq.calls[0]["tool_choice"] == "lookup_faq_by_category"
        assert "3 a 10 dias úteis" in res_faq.final_output

    asyncio.run(verify_modes())
