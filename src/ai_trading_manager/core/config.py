"""Environment-driven application configuration via pydantic-settings."""

from decimal import Decimal
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or local .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Trading Manager"
    environment: str = "development"
    database_url: str = "sqlite+aiosqlite:///./data/trading_manager.db"

    # Workflow & Deterministic Risk Guardrails
    workflow_timezone: str = "Asia/Shanghai"
    default_account_balance: Decimal = Decimal("100000.00000000")
    default_risk_pct: Decimal = Decimal("0.01")
    default_atr_multiplier: Decimal = Decimal("1.20")
    max_red_team_rounds: int = 3
    trigger_cooldown_seconds: int = 900
    default_dxy_hedge_threshold: Decimal = Decimal("105.2000")

    # External Integrations (loaded strictly from env, never hardcoded)
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    llm_api_key: str | None = None
    llm_model: str = "gemini-2.5-pro"


@lru_cache
def get_settings() -> Settings:
    """Return cached singleton application settings."""
    return Settings()
