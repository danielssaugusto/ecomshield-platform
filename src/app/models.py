"""
Domain models (SQLModel tables) and API schemas for the EcomShield platform.

Tables (table=True):  User, Review, Prediction, RefundRequest
Schemas (plain):      Token, TokenData, UserCreate, UserRead,
                      ReviewCreate, ReviewRead,
                      PredictionRead,
                      RefundRequestCreate, RefundRequestRead, RefundRequestUpdate
"""


from datetime import UTC, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, EmailStr, Field as PydanticField, field_validator
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

# ──────────────────────────────────────────────────────────
#  Enums
# ──────────────────────────────────────────────────────────

class UserRole(str, Enum):
    admin = "admin"
    analyst = "analyst"
    viewer = "viewer"


class RefundStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    denied = "denied"


# ──────────────────────────────────────────────────────────
#  SQLModel Tables
# ──────────────────────────────────────────────────────────

class User(SQLModel, table=True):
    # pyrefly: ignore [bad-override]
    __tablename__ = "users"

    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True, max_length=50)
    email: str = Field(unique=True, max_length=255)
    hashed_password: str
    role: UserRole = Field(default=UserRole.viewer)
    disabled: bool = Field(default=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
    )

    # Relationships
    reviews: list["Review"] = Relationship(back_populates="user")
    predictions: list["Prediction"] = Relationship(back_populates="user")
    refund_requests: list["RefundRequest"] = Relationship(back_populates="user")


class Review(SQLModel, table=True):
    # pyrefly: ignore [bad-override]
    __tablename__ = "reviews"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    product_name: str = Field(max_length=255)
    review_title: str | None = Field(default=None, max_length=255)
    review_text: str
    overall_rating: int = Field(ge=1, le=5)
    intent: str | None = Field(default=None, max_length=100)
    sentiment: str | None = Field(default=None, max_length=50)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
    )

    # Relationships
    user: User | None = Relationship(back_populates="reviews")


class Prediction(SQLModel, table=True):
    # pyrefly: ignore [bad-override]
    __tablename__ = "predictions"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    input_data: str
    result: str
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    model_version: str | None = Field(default=None, max_length=50)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
    )

    # Relationships
    user: User | None = Relationship(back_populates="predictions")


class RefundRequest(SQLModel, table=True):
    # pyrefly: ignore [bad-override]
    __tablename__ = "refund_requests"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    order_id: str = Field(max_length=100, index=True)
    reason: str
    amount: float = Field(ge=0.0)
    status: RefundStatus = Field(default=RefundStatus.pending)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
    )

    # Relationships
    user: User | None = Relationship(back_populates="refund_requests")


class Order(SQLModel, table=True):
    # pyrefly: ignore [bad-override]
    __tablename__ = "orders"
    # Única por cliente: um usuário não descobre referências de outro por conflito.
    __table_args__ = (UniqueConstraint("user_id", "reference"),)

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    reference: str = Field(max_length=64, index=True)
    description: str
    status: str = Field(default="created", max_length=32)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
    )


class AgentMessage(SQLModel, table=True):
    """Histórico do chat; fica no banco para sobreviver a reinícios do servidor."""

    # pyrefly: ignore [bad-override]
    __tablename__ = "agent_messages"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    role: str = Field(max_length=16)
    content: str
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
    )


# ──────────────────────────────────────────────────────────
#  API Schemas (no table=True → pure Pydantic)
# ──────────────────────────────────────────────────────────

# ── Auth ──────────────────────────────────────────────────

class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    username: str | None = None

    model_config = ConfigDict(extra="forbid")


# ── User ──────────────────────────────────────────────────

class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    email: EmailStr  # Valida automaticamente se o formato do email é válido
    password: str = Field(min_length=8)

    model_config = ConfigDict(extra="forbid")


class UserRead(BaseModel):
    id: int
    username: str
    email: str
    role: UserRole
    disabled: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ── Review ────────────────────────────────────────────────

class ReviewCreate(BaseModel):
    product_name: str = PydanticField(min_length=1, max_length=255)
    review_title: str | None = PydanticField(default=None, max_length=255)
    review_text: str = PydanticField(min_length=1, max_length=10_000)
    overall_rating: int = PydanticField(ge=1, le=5)
    intent: str | None = PydanticField(default=None, max_length=100)
    sentiment: str | None = PydanticField(default=None, max_length=50)

    model_config = ConfigDict(extra="forbid")


class ReviewRead(BaseModel):
    id: int
    user_id: int
    product_name: str
    review_title: str | None
    review_text: str
    overall_rating: int
    intent: str | None
    sentiment: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ── Prediction ────────────────────────────────────────────

class PredictionRead(BaseModel):
    id: int
    user_id: int
    input_data: str
    result: str
    confidence: float | None
    model_version: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ── RefundRequest ─────────────────────────────────────────

class RefundRequestCreate(BaseModel):
    order_id: str = PydanticField(min_length=1, max_length=100)
    reason: str = PydanticField(min_length=1, max_length=2_000)
    amount: float = PydanticField(ge=0.0, allow_inf_nan=False)

    model_config = ConfigDict(extra="forbid")


class RefundRequestRead(BaseModel):
    id: int
    user_id: int
    order_id: str
    reason: str
    amount: float
    status: RefundStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RefundRequestUpdate(BaseModel):
    status: RefundStatus | None = None
    reason: str | None = PydanticField(default=None, min_length=1, max_length=2_000)

    model_config = ConfigDict(extra="forbid")

    @field_validator("status", "reason")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("O campo não pode ser nulo")
        return value


# ── Order ─────────────────────────────────────────────────

class OrderCreate(BaseModel):
    reference: str = PydanticField(
        min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"
    )
    description: str = PydanticField(min_length=1, max_length=2_000)

    model_config = ConfigDict(extra="forbid")


class OrderRead(BaseModel):
    id: int
    reference: str
    description: str
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ── FAQ ───────────────────────────────────────────────────

class FaqItem(BaseModel):
    category: str
    question: str
    answer: str


class FaqResponse(BaseModel):
    category: str
    items: list[FaqItem]


# ── Agente ────────────────────────────────────────────────

class AgentChatRequest(BaseModel):
    message: str = PydanticField(min_length=1, max_length=2_000)

    model_config = ConfigDict(extra="forbid")

    @field_validator("message")
    @classmethod
    def reject_blank(cls, value):
        if not value.strip():
            raise ValueError("A mensagem não pode estar em branco")
        return value.strip()


class AgentMessageRead(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AgentChatResponse(BaseModel):
    reply: str
    tools: list[str]
