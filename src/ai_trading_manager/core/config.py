"""Environment-driven application configuration via pydantic-settings."""

from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or repo-root .env."""

    model_config = SettingsConfigDict(
        env_file=str(_REPO_ROOT_ENV),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = "AI Trading Manager"
    environment: str = "development"
    database_url: str = "sqlite+aiosqlite:///./data/trading_manager.db"

    # Workflow & Deterministic Risk Guardrails
    workflow_timezone: str = "Asia/Kuala_Lumpur"
    enable_scheduler: bool = True
    scheduler_poll_interval_seconds: int = 60
    scheduler_tick_interval_seconds: float = 15.0
    default_account_balance: Decimal = Decimal("100000.00000000")
    default_risk_pct: Decimal = Decimal("0.01")
    default_atr_multiplier: Decimal = Decimal("1.20")
    max_red_team_rounds: int = 3
    trigger_cooldown_seconds: int = 900
    default_dxy_hedge_threshold: Decimal = Decimal("105.2000")
    economic_calendar_enabled: bool = True
    economic_calendar_url: str = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"
    economic_calendar_ttl_seconds: int = 21600
    pre_event_alert_minutes: int = 30
    whipsaw_lockout_before_minutes: int = 15
    whipsaw_lockout_after_minutes: int = 15

    # External Integrations (loaded strictly from env, never hardcoded)
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    llm_api_key: str | None = None
    llm_model: str = "gemini-3.5-flash-lite"
    enable_news_grounding: bool = True
    twelvedata_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "TWELVEDATA_API_KEY",
            "TWELVE_DATA_API_KEY",
            "twelvedata_api_key",
        ),
    )
    twelvedata_base_url: str = "https://api.twelvedata.com"

    @property
    def resolved_gemini_api_key(self) -> str | None:
        """Resolve Gemini API key from GEMINI_API_KEY or fallback LLM_API_KEY."""
        return self.gemini_api_key or self.llm_api_key

    @property
    def resolved_gemini_model(self) -> str:
        """Resolve Gemini model identifier from GEMINI_MODEL or LLM_MODEL."""
        return self.gemini_model or self.llm_model

    @property
    def resolved_twelvedata_api_key(self) -> str | None:
        """Return stripped Twelve Data API key or None when unset/blank."""
        if self.twelvedata_api_key is None:
            return None
        cleaned = self.twelvedata_api_key.strip()
        return cleaned or None


@lru_cache
def get_settings() -> Settings:
    """Return cached singleton application settings."""
    return Settings()
