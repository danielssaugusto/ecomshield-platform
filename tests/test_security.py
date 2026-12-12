import base64
import hashlib
import re
import uuid

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from sqlmodel import Session, SQLModel, create_engine, select
from sqlmodel.pool import StaticPool

from src.app.auth import create_access_token, get_password_hash
from src.app.config import settings
from src.app.database import get_session
from src.app.models import Prediction, RefundRequest, Review, User, UserRole
from src.app.rate_limiter import auth_rate_limiter
from src.main import app


@pytest.fixture(name="session")
def session_fixture():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture(name="client")
def client_fixture(session: Session):
    def get_session_override():
        yield session

    app.dependency_overrides[get_session] = get_session_override
    auth_rate_limiter.reset()
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()
    auth_rate_limiter.reset()


def create_test_user(session: Session, username: str, email: str, role: UserRole = UserRole.viewer) -> User:
    user = User(
        username=username,
        email=email,
        hashed_password=get_password_hash("password123"),
        role=role,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def get_auth_header(username: str) -> dict[str, str]:
    token = create_access_token(data={"sub": username})
    return {"Authorization": f"Bearer {token}"}


# ── (a) Tentativa de acesso sem token ──────────────────────────────────────────

def test_unauthorized_access_without_token(client: TestClient):
    response = client.get("/users/me")
    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"

    response_refunds = client.get("/refunds/")
    assert response_refunds.status_code == 401


# ── (b) Tentativa de acesso a recurso de outro usuário (BOLA) ─────────

def test_bola_access_other_user_resource_forbidden(client: TestClient, session: Session):
    user_a = create_test_user(session, "usera", "usera@example.com")
    user_b = create_test_user(session, "userb", "userb@example.com")
    assert user_b.id is not None

    # User B's refund request
    refund_b = RefundRequest(
        user_id=user_b.id,
        order_id="ORD-1002",
        reason="Defeito",
        amount=150.0,
    )
    session.add(refund_b)
    session.commit()
    session.refresh(refund_b)

    # User A attempts to access User B's profile
    headers_a = get_auth_header(user_a.username)
    resp_user = client.get(f"/users/{user_b.id}", headers=headers_a)
    assert resp_user.status_code == 403
    assert "Sem permissão" in resp_user.json()["detail"]

    # User A attempts to access User B's refund request
    resp_refund = client.get(f"/refunds/{refund_b.id}", headers=headers_a)
    assert resp_refund.status_code == 403
    assert "Sem permissão" in resp_refund.json()["detail"]


def test_review_and_prediction_are_private(client: TestClient, session: Session):
    user_a = create_test_user(session, "privatea", "privatea@example.com")
    user_b = create_test_user(session, "privateb", "privateb@example.com")
    assert user_b.id is not None
    review_b = Review(
        user_id=user_b.id,
        product_name="Produto",
        review_text="Texto de teste",
        overall_rating=3,
    )
    prediction_b = Prediction(
        user_id=user_b.id,
        input_data="{}",
        result="placeholder",
    )
    session.add(review_b)
    session.add(prediction_b)
    session.commit()
    session.refresh(review_b)
    session.refresh(prediction_b)

    headers_a = get_auth_header(user_a.username)
    assert client.get(f"/reviews/{review_b.id}", headers=headers_a).status_code == 403
    assert client.get(f"/predictions/{prediction_b.id}", headers=headers_a).status_code == 403
    assert client.get("/reviews/", headers=headers_a).json() == []
    assert client.get("/predictions/", headers=headers_a).json() == []


def test_public_registration_creates_viewer(client: TestClient):
    payload = {
        "username": "ordinary",
        "email": "ordinary@example.com",
        "password": "strongpassword123",
    }
    response = client.post("/auth/register", json=payload)
    assert response.status_code == 201
    assert response.json()["role"] == "viewer"


# ── (c) Envio de campo extra no body da request (Pydantic extra='forbid') ──────

def test_extra_fields_in_request_body_rejected(client: TestClient):
    payload = {
        "username": "newuser",
        "email": "newuser@example.com",
        "password": "strongpassword123",
        "extra_unauthorized_field": "hacked_value",
    }
    response = client.post("/auth/register", json=payload)
    assert response.status_code == 422
    errors = response.json()["detail"]
    assert any(err.get("type") == "extra_forbidden" for err in errors)


def test_registration_cannot_assign_admin_role(client: TestClient, session: Session):
    payload = {
        "username": "attacker",
        "email": "attacker@example.com",
        "password": "strongpassword123",
        "role": "admin",
    }
    response = client.post("/auth/register", json=payload)
    assert response.status_code == 422
    assert session.exec(select(User).where(User.username == "attacker")).first() is None


def test_privileged_extra_fields_rejected_in_local_resource_bodies(client: TestClient, session: Session):
    """Campos extras não criam recursos nem alteram o reembolso em banco local."""
    user = create_test_user(session, "local_viewer", "local_viewer@example.com")
    admin = create_test_user(session, "local_admin", "local_admin@example.com", UserRole.admin)
    refund = RefundRequest(user_id=user.id, order_id="LOCAL-1", reason="Teste", amount=20)
    session.add(refund)
    session.commit()
    session.refresh(refund)
    viewer_headers = get_auth_header(user.username)

    review = client.post("/reviews/", headers=viewer_headers, json={
        "product_name": "Produto", "review_text": "Teste", "overall_rating": 5,
        "user_id": admin.id,
    })
    create_refund = client.post("/refunds/", headers=viewer_headers, json={
        "order_id": "LOCAL-2", "reason": "Teste", "amount": 10, "status": "approved",
    })
    update_refund = client.patch(f"/refunds/{refund.id}", headers=get_auth_header(admin.username), json={
        "status": "approved", "amount": 999,
    })
    for response in (review, create_refund, update_refund):
        assert response.status_code == 422
        assert any(error["type"] == "extra_forbidden" for error in response.json()["detail"])
    session.expire_all()
    assert session.exec(select(Review)).all() == []
    assert len(session.exec(select(RefundRequest)).all()) == 1
    saved = session.get(RefundRequest, refund.id)
    assert saved.status.value == "pending"
    assert saved.amount == 20


def test_disabled_user_cannot_login_or_reuse_token(client: TestClient, session: Session):
    user = create_test_user(session, "disabled", "disabled@example.com")
    token = get_auth_header(user.username)
    user.disabled = True
    session.add(user)
    session.commit()

    login = client.post(
        "/auth/token",
        data={"username": user.username, "password": "password123"},
    )
    assert login.status_code == 401
    assert client.get("/users/me", headers=token).status_code == 401


# ── Additional Security Verification Tests ────────────────────────────────────

def test_rate_limiting_on_auth_token_endpoint(client: TestClient, session: Session):
    create_test_user(session, "rateuser", "rateuser@example.com")
    form_data = {"username": "rateuser", "password": "wrongpassword"}

    # Exceed limit of 5 requests
    for _ in range(5):
        client.post("/auth/token", data=form_data)

    # 6th attempt should be blocked by Rate Limiter (429)
    response = client.post("/auth/token", data=form_data)
    assert response.status_code == 429
    assert "Retry-After" in response.headers
    assert "excedido" in response.json()["detail"]


def test_security_headers_and_cors_middleware(client: TestClient):
    response = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert response.status_code == 200
    assert response.headers["Strict-Transport-Security"] == "max-age=31536000; includeSubDomains"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-XSS-Protection"] == "1; mode=block"
    assert "form-action 'self'" in response.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"


def test_docs_use_local_assets_and_specific_csp(client: TestClient):
    response = client.get("/docs")
    assert response.status_code == 200
    assert "/static/swagger-ui-bundle.js" in response.text
    assert "/static/swagger-ui.css" in response.text
    assert "cdn.jsdelivr.net" not in response.text
    assert "sha256-" in response.headers["Content-Security-Policy"]
    assert "'unsafe-inline'" not in response.headers["Content-Security-Policy"]
    inline_script = re.search(rb"<script>(.*?)</script>", response.content, re.DOTALL)
    assert inline_script is not None
    digest = base64.b64encode(hashlib.sha256(inline_script.group(1)).digest()).decode()
    assert f"'sha256-{digest}'" in response.headers["Content-Security-Policy"]
    assert client.get("/static/swagger-ui-bundle.js").status_code == 200
    assert client.get("/static/swagger-ui.css").status_code == 200

    redoc = client.get("/redoc", follow_redirects=False)
    assert redoc.status_code == 307
    assert redoc.headers["location"] == "/docs"

def test_malformed_and_unknown_user_tokens_rejected(client: TestClient):
    assert client.get("/users/me", headers={"Authorization": "Bearer nao.e.jwt"}).status_code == 401
    # token válido na forma, mas de um usuário que não existe
    assert client.get("/users/me", headers=get_auth_header("fantasma")).status_code == 401


def test_viewer_cannot_update_refund_admin_only(client: TestClient, session: Session):
    user = create_test_user(session, "viewer1", "viewer1@example.com")
    assert user.id is not None

    refund = RefundRequest(user_id=user.id, order_id="ORD-1", reason="Defeito", amount=50.0)
    session.add(refund); session.commit(); session.refresh(refund)
    resp = client.patch(f"/refunds/{refund.id}", json={"status": "approved"},
                        headers=get_auth_header("viewer1"))
    assert resp.status_code == 403   # ajuste o corpo ao schema real do PATCH


@pytest.mark.parametrize("payload", [
    {"username": "u1", "email": "nao-é-email", "password": "strongpassword123"},
    {"username": "u2", "email": "u2@example.com", "password": "123"},
    {"username": "", "email": "u3@example.com", "password": "strongpassword123"},
])
def test_register_rejects_invalid_input(client: TestClient, payload):
    assert client.post("/auth/register", json=payload).status_code == 422


def test_sql_injection_style_login_does_not_error(client: TestClient):
    resp = client.post("/auth/token", data={"username": "' OR 1=1 --", "password": "x"})
    assert resp.status_code == 401   # nunca 500 e nunca 200


def test_login_error_does_not_reveal_which_field_was_wrong(client: TestClient, session: Session):
    create_test_user(session, "existe", "existe@example.com")
    r1 = client.post("/auth/token", data={"username": "existe", "password": "errada"})
    r2 = client.post("/auth/token", data={"username": "naoexiste", "password": "errada"})
    assert r1.status_code == r2.status_code == 401
    assert r1.json() == r2.json()

def test_register_repeat_email_rejected(client):
    unique_email = f"test_{uuid.uuid4().hex[:8]}@example.com"
    unique_username = f"user_{uuid.uuid4().hex[:6]}"
    
    payload = {
        "username": unique_username,
        "email": unique_email,
        "password": "StrongPassword123!"
    }
    
    response_1 = client.post("/auth/register", json=payload)
    assert response_1.status_code in [200, 201]
    
    response_2 = client.post("/auth/register", json=payload)
    assert response_2.status_code in [400, 422, 409]


def test_docs_and_openapi_disabled_when_expose_docs_false(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "EXPOSE_DOCS", False)
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc", follow_redirects=False).status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_jwt_includes_iat_claim():
    token = create_access_token(data={"sub": "user_iat"})
    claims = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    assert "iat" in claims
    assert "exp" in claims
    assert claims["iat"] <= claims["exp"]


def test_list_users_viewer_sees_only_self(client: TestClient, session: Session):
    viewer = create_test_user(session, "viewer_only", "viewer_only@example.com")
    create_test_user(session, "other_user", "other_user@example.com")
    create_test_user(session, "admin_user", "admin_user@example.com", role=UserRole.admin)

    resp = client.get("/users/", headers=get_auth_header(viewer.username))
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["username"] == "viewer_only"
