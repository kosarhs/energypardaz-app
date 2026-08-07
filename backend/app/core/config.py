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

    # Comma-separated list of frontend origins allowed to call this API
    # from a browser (see main.py's CORSMiddleware). The Next.js dev server
    # runs on http://localhost:3000 by default.
    CORS_ORIGINS: str = "http://localhost:3000"

    # Integrations (Phase 1: exactly one provider each, per spec §2)
    SMS_PROVIDER: str = ""
    SMS_API_KEY: str = ""
    # Kavenegar requires an explicit sender line on every send - omitting it
    # is rejected with "412: sender line number is not valid", not silently
    # defaulted to some account-wide line.
    SMS_SENDER_LINE: str = ""
    PAYMENT_GATEWAY: str = ""
    PAYMENT_GATEWAY_API_KEY: str = ""

    # Feature/mode flags (see spec §9 and §12)
    PRICE_ENGINE_MODE: str = "config_driven"
    BILL_EXTRACTION_MODE: str = "mock"
    OPTIMIZER_MODE: str = "mock"

    # Invoices (spec §8: "Proforma -> PDF with a unique tracking number and
    # validity date")
    PROFORMA_VALIDITY_DAYS: int = 7


settings = Settings()
