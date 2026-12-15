from secrets import token_urlsafe

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "EcomShield API"
    ENVIRONMENT: str = "development"
    RENDER: bool = False
    EXPOSE_DOCS: bool | None = None

    # Database
    DATABASE_URL: str = "postgresql://ecomshield:ecomshield_dev@localhost:5432/ecomshield"

    # JWT / Auth
    SECRET_KEY: str = Field(default_factory=lambda: token_urlsafe(48))
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    ADMIN_BOOTSTRAP_PASSWORD: str | None = None

    # Agente de atendimento: basta uma das chaves; a do Gemini tem prioridade.
    # Sem nenhuma, só o chat fica indisponível.
    GEMINI_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None
    AGENT_MODEL: str | None = None
    AGENT_MESSAGES_PER_MINUTE: int = 10
    AGENT_MESSAGES_PER_DAY: int = 100

    # CORS
    ALLOWED_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "https://ecomshield-platform.onrender.com",
    ]

    @property
    def agent_key(self) -> str | None:
        return self.GEMINI_API_KEY or self.OPENAI_API_KEY

    @property
    def agent_model(self) -> str:
        default = "gemini-3.1-flash-lite" if self.GEMINI_API_KEY else "gpt-4.1-mini"
        return self.AGENT_MODEL or default

    model_config = {"env_file": ".env", "extra": "ignore"}

    @property
    def docs_enabled(self) -> bool:
        if self.EXPOSE_DOCS is not None:
            return self.EXPOSE_DOCS
        return not (self.RENDER or self.ENVIRONMENT.strip().lower() == "production")


settings = Settings()
