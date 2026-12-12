"""Testes locais das proteções adicionadas à API, sem tráfego externo."""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from threading import Barrier
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.sql.dml import Update
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from src.app.auth import get_current_user
from src.app.database import get_session
from src.app.models import RefundRequest, RefundRequestCreate, RefundRequestUpdate, User, UserRole
from src.app.rate_limiter import InMemoryRateLimiter
from src.app.routers.refunds import update_refund_request
from src.main import app


@pytest.fixture
def admin_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        user = User(username="admin-local", email="admin-local@example.com", hashed_password="unused", role=UserRole.admin)
        session.add(user)
        session.commit()
        session.refresh(user)
        refund = RefundRequest(user_id=user.id, order_id="TESTE-1", reason="Demonstração", amount=25.0)
        session.add(refund)
        session.commit()
        session.refresh(refund)
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_session] = lambda: session
        try:
            yield TestClient(app), session, refund.id
        finally:
            app.dependency_overrides.clear()
    engine.dispose()


def test_refund_update_preserves_normal_flow(admin_client):
    client, _, refund_id = admin_client
    response = client.patch(f"/refunds/{refund_id}", json={"status": "approved"})
    assert response.status_code == 200
    assert response.json()["status"] == "approved"


def test_refund_update_rejects_conflicting_write(admin_client):
    client, session, refund_id = admin_client
    original_execute = session.execute

    def simulate_conflict(statement, *args, **kwargs):
        if isinstance(statement, Update):
            return SimpleNamespace(rowcount=0)
        return original_execute(statement, *args, **kwargs)

    with patch.object(session, "execute", side_effect=simulate_conflict):
        response = client.patch(f"/refunds/{refund_id}", json={"status": "approved"})
    assert response.status_code == 409
    assert session.get(RefundRequest, refund_id).status.value == "pending"


def test_two_simultaneous_refund_updates_do_not_overwrite(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'race.sqlite3'}", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        admin = User(username="admin-race", email="admin-race@example.com", hashed_password="unused", role=UserRole.admin)
        session.add(admin)
        session.commit()
        session.refresh(admin)
        refund = RefundRequest(user_id=admin.id, order_id="TESTE-2", reason="Demonstração", amount=25.0)
        session.add(refund)
        session.commit()
        session.refresh(refund)
        refund_id = refund.id

    barrier = Barrier(2, timeout=10)

    def update_status(target):
        with Session(engine) as session:
            original_get = session.get

            def get_then_wait(*args, **kwargs):
                result = original_get(*args, **kwargs)
                barrier.wait()
                return result

            try:
                with patch.object(session, "get", side_effect=get_then_wait):
                    update_refund_request(refund_id, RefundRequestUpdate(status=target), session, SimpleNamespace(role=UserRole.admin))
                return 200
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(update_status, ("approved", "denied")))
    assert sorted(outcomes) == [200, 409]
    engine.dispose()


def test_validate_refund_fields_and_reject_extra():
    for payload in (
        {"order_id": "A", "reason": "ok", "amount": float("inf")},
        {"order_id": "A", "reason": "ok", "amount": 1, "status": "approved"},
        {"order_id": "A", "reason": "x" * 2001, "amount": 1},
    ):
        with pytest.raises(ValidationError):
            RefundRequestCreate.model_validate(payload)
    with pytest.raises(ValidationError):
        RefundRequestUpdate.model_validate({"status": None})


def test_pagination_limits_are_validated(admin_client):
    client, _, _ = admin_client
    for path in ("/reviews/", "/predictions/", "/refunds/", "/users/"):
        assert client.get(path, params={"limit": 101}).status_code == 422
        assert client.get(path, params={"skip": -1}).status_code == 422


def test_local_rate_limit_counts_concurrent_calls_atomically():
    limiter = InMemoryRateLimiter(max_requests=5, window_seconds=60)
    request = SimpleNamespace(client=SimpleNamespace(host="local-test"))

    def attempt(_):
        try:
            limiter(request)
            return True
        except HTTPException as exc:
            assert exc.status_code == 429
            return False

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(attempt, range(20)))
    assert sum(results) == 5
