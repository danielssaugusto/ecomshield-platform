import base64
import hashlib
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import (
    get_swagger_ui_html,
    get_swagger_ui_oauth2_redirect_html,
)
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from src.app.config import settings
from src.app.database import create_db_and_tables
from src.app.intent_classifier import load_model, router as classify_router
from src.app.routers import agent, auth, faq, orders, predictions, refunds, reviews, users
from src.app.seed import seed_admin


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle for the application."""
    # Startup: create tables and seed the admin user
    create_db_and_tables()
    seed_admin()
    load_model()
    yield
    # Shutdown: nothing to clean up for now


app = FastAPI(
    title=settings.APP_NAME,
    description="API para o projeto com autenticação JWT, banco PostgreSQL e validação Pydantic.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
)

STATIC_DIR = Path(__file__).resolve().parent / "app" / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@app.get("/docs", include_in_schema=False)
def swagger_docs():
    if not settings.docs_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    response = get_swagger_ui_html(
        openapi_url="/openapi.json",
        title=f"{app.title} - Swagger UI",
        oauth2_redirect_url="/docs/oauth2-redirect",
        swagger_js_url="/static/swagger-ui-bundle.js",
        swagger_css_url="/static/swagger-ui.css",
        swagger_favicon_url="/static/favicon.svg",
    )
    inline_script = re.search(rb"<script>(.*?)</script>", response.body, re.DOTALL)
    if inline_script is None:
        raise RuntimeError("Não foi possível calcular o hash CSP do Swagger UI")
    digest = base64.b64encode(hashlib.sha256(inline_script.group(1)).digest()).decode()
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        f"script-src 'self' 'sha256-{digest}'; "
        "style-src 'self'; img-src 'self' data:; "
        "font-src 'self' data:; connect-src 'self'; "
        "object-src 'none'; base-uri 'self'; form-action 'self'; "
        "frame-ancestors 'none';"
    )
    return response


@app.get("/docs/oauth2-redirect", include_in_schema=False)
def swagger_redirect():
    if not settings.docs_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    return get_swagger_ui_oauth2_redirect_html()


@app.get("/redoc", include_in_schema=False)
def redoc_docs():
    """Keep the legacy documentation URL without exposing a weaker CSP page."""
    if not settings.docs_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    return RedirectResponse(url="/docs", status_code=307)


# ── Middleware: HTTP Security Headers ─────────────────────

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    if not settings.docs_enabled and request.url.path in {
        "/docs",
        "/redoc",
        "/openapi.json",
        "/docs/oauth2-redirect",
    }:
        response = JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": "Not Found"},
        )
    else:
        response = await call_next(request)
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; object-src 'none'; base-uri 'self'; "
        "form-action 'self'; frame-ancestors 'none';",
    )
    return response


# ── Middleware: CORS Allowlist ─────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


# ── Routers ───────────────────────────────────────────────

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(reviews.router)
app.include_router(predictions.router)
app.include_router(refunds.router)
app.include_router(classify_router)
app.include_router(orders.router)
app.include_router(faq.router)
app.include_router(agent.router)


# ── Health Check ──────────────────────────────────────────

@app.get("/health", tags=["Health Check"])
def health_check():
    return {
        "status": "ok",
        "message": "API operacional",
    }

# ── Home Page (Frontend) ───────────────────────────────

@app.get("/", include_in_schema=False)
def read_root():
    """Serve o frontend (index.html) na raiz da aplicação."""
    index = FRONTEND_DIR / "index.html"
    html_bytes = index.read_bytes()

    # Compute SHA-256 hash of every inline <script> block so the strict
    # Content-Security-Policy set by the security-headers middleware allows them.
    hashes = []
    for m in re.finditer(rb"<script>(.*?)</script>", html_bytes, re.DOTALL):
        digest = base64.b64encode(hashlib.sha256(m.group(1)).digest()).decode()
        hashes.append(f"'sha256-{digest}'")

    script_src = " ".join(["'self'"] + hashes) if hashes else "'self'"

    from fastapi.responses import HTMLResponse
    response = HTMLResponse(content=html_bytes.decode("utf-8"))
    response.headers["Content-Security-Policy"] = (
        f"default-src 'self'; script-src {script_src}; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "font-src 'self' data:; connect-src 'self'; "
        "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none';"
    )
    return response
