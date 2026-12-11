"""Functional checks for the agent integration with the primary API."""
import asyncio
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

from agents.tool_context import ToolContext
from fastapi.testclient import TestClient

from src.app.auth import get_current_user
from src.main import app


class FakeModel:
    classes_ = ["cancel", "track"]


def test_main_api_loads_model_on_startup():
    with patch("src.main.create_db_and_tables"), patch("src.main.seed_admin"), patch("src.main.load_model") as load:
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
        load.assert_called_once_with()


def test_main_api_classifies_using_authenticated_user():
    class Model(FakeModel):
        def predict_proba(self, messages):
            import numpy as np

            assert messages == ["Where is my order?"]
            return np.array([[0.1, 0.9]])

    app.dependency_overrides[get_current_user] = lambda: object()
    try:
        with patch("src.app.intent_classifier.load_model", return_value=Model()):
            response = TestClient(app).post("/classify", json={"text": "Where is my order?"})
        assert response.status_code == 200
        assert response.json() == {"intent": "track", "probability": 0.9}
    finally:
        app.dependency_overrides.clear()


def test_main_api_classification_requires_authentication():
    response = TestClient(app).post("/classify", json={"text": "Where is my order?"})
    assert response.status_code == 401


def test_refund_tool_calls_main_api_with_typed_identifier():
    path = Path(__file__).resolve().parents[1] / "agents" / "customer_service_agent.py"
    spec = importlib.util.spec_from_file_location("tp5_customer_agent", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    response = type("Response", (), {"ok": True, "text": '{"id":7,"status":"pending"}'})()
    with patch.object(module, "API_TOKEN", "test-token"), patch.object(module.requests, "request", return_value=response) as request:
        args = json.dumps({"payload": {"refund_id": 7}})
        context = ToolContext(context=None, tool_name="lookup_refund_status", tool_call_id="test", tool_arguments=args)
        result = asyncio.run(module.lookup_refund_status.on_invoke_tool(context, args))
    assert json.loads(result)["id"] == 7
    assert request.call_args.kwargs["method"] == "GET"
    assert request.call_args.kwargs["url"].endswith("/refunds/7")
