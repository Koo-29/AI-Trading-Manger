"""Deterministic playbook outcome grading & R-multiple aggregation (zero LLM calls)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from ai_trading_manager.db.models.enums import PlaybookOutcome
from ai_trading_manager.db.models.workflow import DailyPlaybook, TriggerEvent
from ai_trading_manager.engine.risk_engine import PRICE_QUANT
from ai_trading_manager.schemas.market import OHLCVBar

R_QUANT = Decimal("0.01")
PCT_QUANT = Decimal("0.1")


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g., from SQLite) to UTC-aware."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _quantize_r(val: Decimal) -> Decimal:
    """Round an R-multiple cleanly to 2 decimal places."""
    return val.quantize(R_QUANT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class OutcomeGradeInput:
    """Deterministic inputs required to grade a DailyPlaybook's realized outcome."""

    breakout_price: Decimal
    target_price: Decimal
    invalidation_level: Decimal
    triggers: Sequence[TriggerEvent]
    intraday_bars: Sequence[OHLCVBar] = ()
    actual_high: Decimal | None = None
    actual_low: Decimal | None = None
    actual_close: Decimal | None = None
    cutoff_utc: datetime | None = None


@dataclass(frozen=True, slots=True)
class OutcomeGradeResult:
    """Graded outcome and realized R-multiple (None when NO_TRADE)."""

    outcome: PlaybookOutcome
    realized_r: Decimal | None
    graded_at: datetime


@dataclass(frozen=True, slots=True)
class EquityCurvePoint:
    """Single chronological point on the cumulative realized-R curve."""

    trading_date: str
    playbook_id: int
    outcome: str
    trade_r: str
    cumulative_r: str


@dataclass(frozen=True, slots=True)
class PerformanceAggregate:
    """Aggregated deterministic Manager signal performance metrics."""

    symbol: str
    win_rate: str
    total_triggered: int
    wins: int
    losses: int
    open_or_expired: int
    no_trade_count: int
    net_r: str
    avg_win_r: str
    guardrail_saves: int
    equity_curve: tuple[EquityCurvePoint, ...]


def grade_playbook_outcome(
    params: OutcomeGradeInput,
    now_utc: datetime | None = None,
) -> OutcomeGradeResult:
    """Deterministically grade a playbook between entry trigger and 04:43 MYT cutoff.

    - Un-triggered setups (no Scenario A/B trigger) are graded `NO_TRADE` with
      `realized_r = None` and excluded from the win-rate denominator.
    - Triggered setups check chronological intraday bars first (conservative same-bar tie
      breaking SL before TP1) and fall back to daily high/low/close or trigger history.
    """
    graded_at = _ensure_utc(now_utc or datetime.now(UTC))
    entry_triggers = sorted(
        (t for t in params.triggers if t.scenario_code in {"A", "B"}),
        key=lambda t: _ensure_utc(t.triggered_at),
    )
    if not entry_triggers:
        return OutcomeGradeResult(
            outcome=PlaybookOutcome.NO_TRADE,
            realized_r=None,
            graded_at=graded_at,
        )

    entry_trigger = entry_triggers[0]
    entry_ts = _ensure_utc(entry_trigger.triggered_at)
    cutoff = _ensure_utc(params.cutoff_utc) if params.cutoff_utc is not None else graded_at

    entry = entry_trigger.trigger_price
    sl = params.invalidation_level
    risk_unit = entry - sl
    if risk_unit <= Decimal("0"):
        return OutcomeGradeResult(
            outcome=PlaybookOutcome.EXPIRED,
            realized_r=Decimal("0.00"),
            graded_at=graded_at,
        )

    if entry_trigger.scenario_code == "A":
        tp2 = params.target_price
        tp1 = ((params.breakout_price + params.target_price) / Decimal("2")).quantize(
            PRICE_QUANT, rounding=ROUND_HALF_UP
        )
    else:
        tp1 = params.breakout_price
        tp2 = params.target_price

    tp1_r = _quantize_r((tp1 - entry) / risk_unit)
    tp2_r = _quantize_r((tp2 - entry) / risk_unit)

    sl_trigger_after_entry = any(
        t.scenario_code in {"C", "INVALIDATION"} and _ensure_utc(t.triggered_at) >= entry_ts
        for t in params.triggers
    )

    post_bars = sorted(
        (b for b in params.intraday_bars if entry_ts <= _ensure_utc(b.timestamp) <= cutoff),
        key=lambda b: _ensure_utc(b.timestamp),
    )

    if post_bars:
        hit_tp1 = False
        for bar in post_bars:
            if not hit_tp1 and bar.low <= sl:
                return OutcomeGradeResult(
                    outcome=PlaybookOutcome.LOSS,
                    realized_r=Decimal("-1.00"),
                    graded_at=graded_at,
                )
            if bar.high >= tp2:
                return OutcomeGradeResult(
                    outcome=PlaybookOutcome.WIN,
                    realized_r=tp2_r,
                    graded_at=graded_at,
                )
            if bar.high >= tp1:
                hit_tp1 = True

        if hit_tp1:
            return OutcomeGradeResult(
                outcome=PlaybookOutcome.WIN,
                realized_r=tp1_r,
                graded_at=graded_at,
            )
        if sl_trigger_after_entry:
            return OutcomeGradeResult(
                outcome=PlaybookOutcome.LOSS,
                realized_r=Decimal("-1.00"),
                graded_at=graded_at,
            )
        mtm_r = max(Decimal("-1.00"), _quantize_r((post_bars[-1].close - entry) / risk_unit))
        return OutcomeGradeResult(
            outcome=PlaybookOutcome.EXPIRED,
            realized_r=mtm_r,
            graded_at=graded_at,
        )

    # Fallback path when intraday bars post-trigger are unavailable (daily OHLC / backfill)
    low = params.actual_low
    high = params.actual_high
    close = params.actual_close

    if low is not None and low <= sl:
        sl_lost = (
            high is None
            or high < tp1
            or sl_trigger_after_entry
            or (close is not None and close < tp1)
        )
        if sl_lost:
            return OutcomeGradeResult(
                outcome=PlaybookOutcome.LOSS,
                realized_r=Decimal("-1.00"),
                graded_at=graded_at,
            )

    if high is not None and high >= tp2:
        return OutcomeGradeResult(
            outcome=PlaybookOutcome.WIN,
            realized_r=tp2_r,
            graded_at=graded_at,
        )
    if high is not None and high >= tp1:
        return OutcomeGradeResult(
            outcome=PlaybookOutcome.WIN,
            realized_r=tp1_r,
            graded_at=graded_at,
        )
    if sl_trigger_after_entry:
        return OutcomeGradeResult(
            outcome=PlaybookOutcome.LOSS,
            realized_r=Decimal("-1.00"),
            graded_at=graded_at,
        )
    if close is not None:
        mtm_r = max(Decimal("-1.00"), _quantize_r((close - entry) / risk_unit))
        return OutcomeGradeResult(
            outcome=PlaybookOutcome.EXPIRED,
            realized_r=mtm_r,
            graded_at=graded_at,
        )

    return OutcomeGradeResult(
        outcome=PlaybookOutcome.OPEN,
        realized_r=Decimal("0.00"),
        graded_at=graded_at,
    )


def aggregate_performance_metrics(
    playbooks: Sequence[DailyPlaybook],
    guardrail_saves: int,
    symbol: str = "XAU/USD",
) -> PerformanceAggregate:
    """Aggregate win rate, Net R, Avg Win R, and equity curve using pure Decimal math."""
    triggered_outcomes = {
        PlaybookOutcome.WIN.value,
        PlaybookOutcome.LOSS.value,
        PlaybookOutcome.OPEN.value,
        PlaybookOutcome.EXPIRED.value,
    }

    wins = 0
    losses = 0
    open_or_expired = 0
    no_trade_count = 0
    net_r = Decimal("0.00")
    win_r_total = Decimal("0.00")
    curve: list[EquityCurvePoint] = []

    ordered = sorted(playbooks, key=lambda p: (p.trading_date, p.id))
    for pb in ordered:
        outcome = pb.outcome
        if outcome == PlaybookOutcome.NO_TRADE.value:
            no_trade_count += 1
            continue
        if outcome not in triggered_outcomes:
            continue

        trade_r = _quantize_r(pb.realized_r) if pb.realized_r is not None else Decimal("0.00")
        net_r += trade_r
        if outcome == PlaybookOutcome.WIN.value:
            wins += 1
            win_r_total += trade_r
        elif outcome == PlaybookOutcome.LOSS.value:
            losses += 1
        else:
            open_or_expired += 1

        curve.append(
            EquityCurvePoint(
                trading_date=pb.trading_date.isoformat(),
                playbook_id=pb.id,
                outcome=outcome,
                trade_r=f"{trade_r:.2f}",
                cumulative_r=f"{net_r:.2f}",
            )
        )

    total_triggered = wins + losses + open_or_expired
    win_rate = (
        ((Decimal(wins) * Decimal("100")) / Decimal(total_triggered)).quantize(
            PCT_QUANT, rounding=ROUND_HALF_UP
        )
        if total_triggered > 0
        else Decimal("0.0")
    )
    avg_win_r = _quantize_r(win_r_total / Decimal(wins)) if wins > 0 else Decimal("0.00")

    return PerformanceAggregate(
        symbol=symbol,
        win_rate=f"{win_rate:.1f}",
        total_triggered=total_triggered,
        wins=wins,
        losses=losses,
        open_or_expired=open_or_expired,
        no_trade_count=no_trade_count,
        net_r=f"{net_r:.2f}",
        avg_win_r=f"{avg_win_r:.2f}",
        guardrail_saves=guardrail_saves,
        equity_curve=tuple(curve),
    )
