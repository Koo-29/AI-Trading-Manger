"""SQLAlchemy 2.0 ORM models for the 24-hour multi-agent gold workflow."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ai_trading_manager.db.base import Base, TimestampMixin, utc_now
from ai_trading_manager.db.models.enums import AgentType, PlaybookStatus, RedTeamVerdict

NUMERIC_MONEY = Numeric(18, 8)


class DailyPlaybook(TimestampMixin, Base):
    """Daily gold trading playbook ('Today's Playbook · Gold')."""

    __tablename__ = "daily_playbooks"
    __table_args__ = (
        UniqueConstraint("trading_date", "symbol", name="uq_daily_playbooks_date_symbol"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trading_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, default="XAUUSD", index=True)
    status: Mapped[PlaybookStatus] = mapped_column(
        Enum(PlaybookStatus, native_enum=False),
        nullable=False,
        default=PlaybookStatus.DRAFT,
        index=True,
    )
    revision_round: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    thesis_summary: Mapped[str] = mapped_column(Text, nullable=False)
    scenarios_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)

    # Deterministic Risk Engine locked outputs (Numeric(18, 8) -> Decimal)
    spot_price: Mapped[Decimal] = mapped_column(NUMERIC_MONEY, nullable=False)
    breakout_price: Mapped[Decimal] = mapped_column(NUMERIC_MONEY, nullable=False)
    target_price: Mapped[Decimal] = mapped_column(NUMERIC_MONEY, nullable=False)
    invalidation_level: Mapped[Decimal | None] = mapped_column(NUMERIC_MONEY, nullable=True)
    max_position_size: Mapped[Decimal | None] = mapped_column(NUMERIC_MONEY, nullable=True)
    atr_value: Mapped[Decimal | None] = mapped_column(NUMERIC_MONEY, nullable=True)
    briefing_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Automated 04:43 MYT post-mortem outcome grading (pure Decimal R)
    outcome: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    realized_r: Mapped[Decimal | None] = mapped_column(NUMERIC_MONEY, nullable=True)
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    reviews: Mapped[list["RedTeamReview"]] = relationship(
        back_populates="playbook",
        cascade="all, delete-orphan",
    )
    triggers: Mapped[list["TriggerEvent"]] = relationship(
        back_populates="playbook",
        cascade="all, delete-orphan",
    )
    lessons: Mapped[list["LessonLearnedRule"]] = relationship(back_populates="source_playbook")


class RedTeamReview(Base):
    """Adversarial Red Team audit record for a playbook revision."""

    __tablename__ = "red_team_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    playbook_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("daily_playbooks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    revision_round: Mapped[int] = mapped_column(Integer, nullable=False)
    verdict: Mapped[RedTeamVerdict] = mapped_column(
        Enum(RedTeamVerdict, native_enum=False),
        nullable=False,
    )
    bear_case_summary: Mapped[str] = mapped_column(Text, nullable=False)
    flaws_found: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    required_hedges: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    referenced_lesson_ids: Mapped[list[int]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    playbook: Mapped[DailyPlaybook] = relationship(back_populates="reviews")


class LessonLearnedRule(TimestampMixin, Base):
    """Dynamic post-mortem rule injected into next-day Strategist & Red Team."""

    __tablename__ = "lesson_learned_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_playbook_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("daily_playbooks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, default="XAUUSD", index=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_text: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_weight: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    source_playbook: Mapped[DailyPlaybook | None] = relationship(back_populates="lessons")


class MarketPulseSnapshot(Base):
    """Cross-asset market snapshot & deterministic correlation anomaly record."""

    __tablename__ = "market_pulse_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trading_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, default="XAUUSD", index=True)
    asset_prices: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False, default=dict)
    corr_xau_dxy: Mapped[Decimal] = mapped_column(NUMERIC_MONEY, nullable=False)
    corr_xau_btc: Mapped[Decimal] = mapped_column(NUMERIC_MONEY, nullable=False)
    corr_xau_equities: Mapped[Decimal] = mapped_column(NUMERIC_MONEY, nullable=False)
    anomaly_detected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    anomaly_tags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    scanned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


class AgentAnalysisReport(Base):
    """Structured JSON report emitted by deterministic or generative analyst nodes."""

    __tablename__ = "agent_analysis_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trading_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, default="XAUUSD", index=True)
    agent_type: Mapped[AgentType] = mapped_column(
        Enum(AgentType, native_enum=False),
        nullable=False,
        index=True,
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    bias: Mapped[str] = mapped_column(String(16), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    is_deterministic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


class TriggerEvent(Base):
    """Deterministic 24/7 Trigger Engine alert emitted when a scenario/risk rule fires."""

    __tablename__ = "trigger_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    playbook_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("daily_playbooks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scenario_code: Mapped[str] = mapped_column(String(16), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    trigger_price: Mapped[Decimal] = mapped_column(NUMERIC_MONEY, nullable=False)
    invalidation_level: Mapped[Decimal] = mapped_column(NUMERIC_MONEY, nullable=False)
    max_position_size: Mapped[Decimal] = mapped_column(NUMERIC_MONEY, nullable=False)
    rule_matched: Mapped[str] = mapped_column(String(255), nullable=False)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    playbook: Mapped[DailyPlaybook] = relationship(back_populates="triggers")
