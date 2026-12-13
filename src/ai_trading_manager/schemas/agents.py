"""Pydantic v2 structured DTOs for generative AI agents and orchestrator APIs."""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

SentimentBias = Literal["BULLISH", "BEARISH", "NEUTRAL"]
LlmMode = Literal["gemini", "offline_mock"]
LessonCategory = Literal["THESIS", "TIMING", "SIZING", "EXECUTION", "MACRO", "PSYCHOLOGY"]


class NewsAnalystOutput(BaseModel):
    """Structured JSON emitted by News Agent."""

    summary: str
    bias: SentimentBias
    catalysts: list[str]


class MacroAnalystOutput(BaseModel):
    """Structured JSON emitted by Macro Agent."""

    summary: str
    bias: SentimentBias
    ust_30y_yield_pct: str
    rate_cut_prob_pct: str
    regime_tag: str


class SentimentAnalystOutput(BaseModel):
    """Structured JSON emitted by Sentiment & Price-in Agent."""

    summary: str
    bias: SentimentBias
    cot_net_long: str
    etf_flows_usd: str
    price_in_score: int = Field(ge=0, le=100)
    price_in_label: str
    candle_sentiment: str


class StrategistScenario(BaseModel):
    """If-Then conditional execution branch proposed by Strategist Agent."""

    code: Literal["A", "B", "C", "HEDGE"]
    title: str
    condition: str
    action: Literal["LONG", "SHORT", "WAIT_CONFIRM", "REDUCE", "FLAT"]
    trigger_price: Decimal
    target_price: Decimal | None = None
    confirmation_note: str = ""
    added_by: str | None = None


class StrategistPlaybookOutput(BaseModel):
    """Structured JSON playbook draft synthesized by Strategist Agent."""

    thesis_summary: str
    scenarios: list[StrategistScenario]
    proposed_invalidation_level: Decimal
    proposed_max_position_size: Decimal
    hedge_rules: list[str]
    applied_lesson_ids: list[int]


class RedTeamAuditOutput(BaseModel):
    """Adversarial bear-case & past-thesis audit output from Red Team Agent."""

    verdict: Literal["APPROVED", "REJECTED"]
    bear_case_summary: str
    flaws: list[str]
    required_hedges: list[str]
    referenced_lesson_ids: list[int]


class LessonCandidateDTO(BaseModel):
    """Dynamic post-mortem rule candidate distilled by Reviewer Agent."""

    category: LessonCategory
    rule_text: str
    confidence_weight: int = Field(default=3, ge=1, le=5)


class ReviewerPostMortemOutput(BaseModel):
    """Next-day post-mortem audit emitted by Reviewer Agent."""

    summary: str
    thesis_accuracy_score: int = Field(ge=1, le=5)
    timing_assessment: str
    sizing_assessment: str
    execution_deviation: str
    psychological_biases: list[str]
    new_lessons: list[LessonCandidateDTO]


class PremarketRunRequest(BaseModel):
    """POST /api/v1/agents/run-premarket request payload."""

    max_red_team_rounds: int = Field(default=2, ge=1, le=3)
    dispatch_telegram: bool = False
    use_live_feed: bool = True


class PremarketRunResponse(BaseModel):
    """POST /api/v1/agents/run-premarket response payload."""

    playbook_id: int
    trading_date: str
    status: str
    revision_round: int
    red_team_verdict: Literal["APPROVED", "REJECTED"]
    llm_mode: LlmMode
    spot_price: str
    invalidation_level: str
    max_position_size_oz: str
    guardrail_overrides: list[str]
    applied_lesson_ids: list[int]
    telegram_dispatched: bool


class DailyReviewRequest(BaseModel):
    """POST /api/v1/agents/run-review request payload."""

    playbook_id: int | None = None
    actual_open: Decimal
    actual_high: Decimal
    actual_low: Decimal
    actual_close: Decimal
    notes: str | None = None


class DailyReviewResponse(BaseModel):
    """POST /api/v1/agents/run-review response payload."""

    playbook_id: int
    status: str
    llm_mode: LlmMode
    thesis_accuracy_score: int
    psychological_biases: list[str]
    lessons_created: list[LessonCandidateDTO]
    created_lesson_ids: list[int]
    outcome: str | None = None
    realized_r: str | None = None


class RedTeamReviewDTO(BaseModel):
    """GET /api/v1/playbooks/{playbook_id}/reviews response item."""

    id: int
    playbook_id: int
    revision_round: int
    verdict: str
    bear_case_summary: str
    flaws_found: list[str]
    required_hedges: list[str]
    referenced_lesson_ids: list[int]
    created_at: datetime
