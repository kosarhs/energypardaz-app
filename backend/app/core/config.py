"""
Application settings.

Everything here is read from environment variables (see `.env.example` in the
project root). Nothing sensitive is ever hardcoded — see CURSOR_RULES.md.

This is intentionally minimal at the skeleton stage: just enough settings to
start the app and connect to Postgres/Redis. Auth, pricing, and integration
settings will be filled in as those modules are built.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # General
    APP_NAME: str = "Electricity Platform API"
    ENV: str = "development"
    DEBUG: bool = True

    # Database / cache
    DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/electricity_platform"
    REDIS_URL: str = "redis://localhost:6379/0"

    # Auth (used by later modules, kept here now per the decided tech stack)
    JWT_SECRET: str = "change-me"
    JWT_ACCESS_TTL_MIN: int = 15
    JWT_REFRESH_TTL_DAYS: int = 30

    # Integrations (Phase 1: exactly one provider each, per spec §2)
    SMS_PROVIDER: str = ""
    SMS_API_KEY: str = ""
    PAYMENT_GATEWAY: str = ""
    PAYMENT_GATEWAY_API_KEY: str = ""

    # Feature/mode flags (see spec §9 and §12)
    PRICE_ENGINE_MODE: str = "config_driven"
    BILL_EXTRACTION_MODE: str = "mock"
    OPTIMIZER_MODE: str = "mock"


settings = Settings()
