"""Pydantic v2 DTOs for 24/7 deterministic Trigger Engine and Telegram notifications."""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from ai_trading_manager.schemas.calendar import EconomicEvent

TriggerScenarioCode = Literal["A", "B", "C", "HEDGE", "INVALIDATION", "PRE_EVENT_HEDGE"]
TriggerDirection = Literal["LONG", "SHORT", "REDUCE", "FLAT"]


class TriggerEvaluationInput(BaseModel):
    """Inputs for deterministic zero-LLM trigger evaluation."""

    playbook_id: int
    symbol: str = "XAUUSD"
    playbook_status: str
    current_price: Decimal
    dxy_price: Decimal | None = None
    breakout_price: Decimal
    pullback_low: Decimal
    pullback_high: Decimal
    invalidation_level: Decimal
    max_position_size: Decimal
    dxy_hedge_threshold: Decimal = Decimal("105.2000")
    already_alerted_codes: set[str] = Field(default_factory=set)
    last_triggered_at_by_code: dict[str, datetime] = Field(default_factory=dict)
    cooldown_seconds: int = 900
    single_fire_per_playbook: bool = True
    respect_weekend_closure: bool = True
    upcoming_high_impact_events: list[EconomicEvent] = Field(default_factory=list)
    pre_event_alert_minutes: int = 30
    whipsaw_lockout_before_minutes: int = 15
    whipsaw_lockout_after_minutes: int = 15
    evaluated_at: datetime


class TriggerMatch(BaseModel):
    """Single deterministic trigger match produced by the 24/7 rule watcher."""

    playbook_id: int
    scenario_code: TriggerScenarioCode
    direction: TriggerDirection
    trigger_price: Decimal
    invalidation_level: Decimal
    max_position_size: Decimal
    rule_matched: str


class TriggerEvaluationResult(BaseModel):
    """Outcome of one deterministic trigger watcher evaluation cycle."""

    evaluated_at: datetime
    silent: bool
    matches: list[TriggerMatch] = Field(default_factory=list)
    suppressed_codes: list[str] = Field(default_factory=list)


class TriggerEvaluateRequest(BaseModel):
    """POST /api/v1/triggers/evaluate request body."""

    current_price: Decimal | None = None
    dxy_price: Decimal | None = None
    dispatch_telegram: bool = True
    respect_weekend_closure: bool = False
    evaluated_at_utc: datetime | None = None


class TriggerEventDTO(BaseModel):
    """Persisted TriggerEvent serialized for API consumers."""

    id: int
    playbook_id: int
    scenario_code: str
    direction: str
    trigger_price: str
    invalidation_level: str
    max_position_size: str
    max_position_size_lots: str
    rule_matched: str
    notified_at: datetime | None
    triggered_at: datetime


class TriggerEvaluateResponse(BaseModel):
    """POST /api/v1/triggers/evaluate response payload."""

    evaluated_at_utc: datetime
    playbook_id: int
    playbook_status: str
    current_price: str
    silent: bool
    triggered_count: int
    suppressed_codes: list[str]
    events: list[TriggerEventDTO]
    telegram_dispatched: bool
    telegram_mode: Literal["telegram", "dry_run", "silent"]
