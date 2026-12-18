from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    BOT_TOKEN: str
    OWNER_IDS: str = ""

    DATABASE_URL: str

    REDIS_URL: str = "redis://localhost:6379/0"

    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 10080

    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str
    CORS_ORIGINS: str = "http://localhost:8000,http://127.0.0.1:8000"
    WEBAPP_URL: str = ""

    ENVIRONMENT: str = "development"
    TELEGRAM_API_ID: int | None = None
    TELEGRAM_API_HASH: str = ""
    USERBOT_PHONE: str = ""
    USERBOT_SESSION_NAME: str = "shn_userbot"
    USERBOT_ENABLED: bool = True
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-flash-lite-latest"
    TAVILY_API_KEY: str = ""
    AI_WEB_SEARCH_ENABLED: bool = True

    @field_validator("DATABASE_URL")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        value = value.strip()
        if value.startswith("postgres://"):
            value = value.replace("postgres://", "postgresql+asyncpg://", 1)
        elif value.startswith("postgresql://"):
            value = value.replace("postgresql://", "postgresql+asyncpg://", 1)
        elif value.startswith("postgresql+psycopg"):
            value = value.replace("postgresql+psycopg", "postgresql+asyncpg", 1)
        return value

    @model_validator(mode="after")
    def validate_deployment_secrets(self):
        if not self.BOT_TOKEN or self.BOT_TOKEN == "change-me":
            raise ValueError("BOT_TOKEN must be configured")
        if not self.JWT_SECRET or self.JWT_SECRET in {"change-me", "secret", "jwt-secret"}:
            raise ValueError("JWT_SECRET must be configured with a strong random value")
        if len(self.JWT_SECRET) < 32:
            raise ValueError("JWT_SECRET must contain at least 32 characters")
        if not self.ADMIN_USERNAME:
            raise ValueError("ADMIN_USERNAME must be configured")
        if not self.ADMIN_PASSWORD or self.ADMIN_PASSWORD in {"1234", "change-me", "admin"}:
            raise ValueError("ADMIN_PASSWORD must be changed from insecure default values")
        return self

    @property
    def owner_ids_list(self) -> List[int]:
        if not self.OWNER_IDS:
            return []
        return [int(x.strip()) for x in self.OWNER_IDS.split(",") if x.strip()]

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


settings = Settings()