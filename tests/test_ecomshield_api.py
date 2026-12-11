"""Integration tests for the E-ComShield TP4/TP5 FastAPI application."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ecomshield.db import models  # noqa: F401
from ecomshield.db.database import Base, get_db
from ecomshield.main import app


@pytest.fixture(name="client")
def ecomshield_client_fixture():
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

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _register_and_login(client: TestClient, email: str, password: str = "SenhaForte123!") -> dict[str, str]:
    reg = client.post("/auth/register", json={"email": email, "password": password})
    assert reg.status_code == 201
    tok = client.post("/auth/token", data={"username": email, "password": password})
    assert tok.status_code == 200
    token = tok.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_ecomshield_health(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_ecomshield_orders_bola_and_list(client: TestClient):
    headers_alice = _register_and_login(client, "alice@example.com")
    headers_bob = _register_and_login(client, "bob@example.com")

    created = client.post(
        "/orders",
        headers=headers_alice,
        json={"reference": "PED-001", "description": "Notebook para entrega"},
    )
    assert created.status_code == 201
    assert created.json()["status"] == "created"

    # Duplicate reference is rejected.
    dup = client.post(
        "/orders",
        headers=headers_alice,
        json={"reference": "PED-001", "description": "Duplicado"},
    )
    assert dup.status_code == 409

    # Owner can read and list their own order.
    own_get = client.get("/orders/PED-001", headers=headers_alice)
    assert own_get.status_code == 200
    assert own_get.json()["reference"] == "PED-001"

    own_list = client.get("/orders", headers=headers_alice)
    assert own_list.status_code == 200
    assert len(own_list.json()) == 1

    # Another user cannot read or list Alice's order (BOLA isolation).
    assert client.get("/orders/PED-001", headers=headers_bob).status_code == 404
    assert client.get("/orders", headers=headers_bob).json() == []


def test_ecomshield_classify_and_faq(client: TestClient):
    assert client.post("/classify", json={"text": "where is my order"}).status_code == 401
    assert client.get("/faq", params={"category": "entrega"}).status_code == 401

    headers = _register_and_login(client, "clara@example.com")

    classified = client.post(
        "/classify",
        headers=headers,
        json={"text": "I want a refund for my damaged item"},
    )
    assert classified.status_code == 200
    body = classified.json()
    assert isinstance(body["intent"], str) and body["intent"]
    assert 0.0 <= body["probability"] <= 1.0

    faq = client.get("/faq", headers=headers, params={"category": "reembolso"})
    assert faq.status_code == 200
    faq_body = faq.json()
    assert faq_body["category"] == "reembolso"
    assert len(faq_body["items"]) >= 1

    bad_faq = client.get("/faq", headers=headers, params={"category": "inexistente"})
    assert bad_faq.status_code == 422
