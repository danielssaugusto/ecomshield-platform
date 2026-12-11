"""Shared pytest bootstrap so SQLAlchemy engines initialize without a live Postgres server."""
import os

# Override Docker Compose's `postgresql://...@db:5432/...` from `.env` before app modules load.
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
