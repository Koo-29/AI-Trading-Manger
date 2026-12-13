"""Deterministic 24/7 Silent Trigger Watcher Engine (Zero LLM, Decimal-only).

Evaluates real-time quotes against an active WATCHING/TRIGGERED playbook's Scenarios A/B/C
and Red Team DXY hedge conditions with cooldown-based noise suppression.
Zero LLM calls, zero HTTP calls, zero ORM/DB imports.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from decimal import ROUND_DOWN, Decimal

from ai_trading_manager.schemas.calendar import EconomicEvent
from ai_trading_manager.schemas.trigger import (
    TriggerEvaluationInput,
    TriggerEvaluationResult,
    TriggerMatch,
)

SIZE_QUANT = Decimal("0.0001")
ZERO = Decimal("0")
HALF = Decimal("0.50")
ACTIVE_WATCH_STATUSES = frozenset({"WATCHING", "TRIGGERED"})
MYT_TZ = timezone(timedelta(hours=8))


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize SQLite naive timestamps or aware datetimes to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def is_spot_gold_weekend_closed(dt_utc: datetime, market_tz: tzinfo = MYT_TZ) -> bool:
    """Return True during spot XAU/USD weekend closure (Sat 05:00 MYT - Mon 06:00 MYT)."""
    local_dt = _ensure_utc(dt_utc).astimezone(market_tz)
    weekday = local_dt.weekday()  # Mon=0 .. Sat=5, Sun=6
    hm = (local_dt.hour, local_dt.minute)
    if weekday == 5 and hm >= (5, 0):
        return True
    if weekday == 6:
        return True
    return weekday == 0 and hm < (6, 0)


def is_in_whipsaw_lockout(
    eval_utc: datetime,
    events: Sequence[EconomicEvent],
    before_minutes: int = 15,
    after_minutes: int = 15,
) -> EconomicEvent | None:
    """Return matching USD High-impact event if eval_utc is inside [T - before, T + after]."""
    now_utc = _ensure_utc(eval_utc)
    for event in events:
        if event.country.upper() != "USD" or event.impact != "High":
            continue
        event_utc = _ensure_utc(event.scheduled_at_utc)
        delta_minutes = (event_utc - now_utc).total_seconds() / 60.0
        if -after_minutes <= delta_minutes <= before_minutes:
            return event
    return None


def find_pre_event_alert(
    eval_utc: datetime,
    events: Sequence[EconomicEvent],
    alert_minutes: int = 30,
) -> EconomicEvent | None:
    """Return soonest USD High-impact event when 0 < minutes_until_event <= alert_minutes."""
    now_utc = _ensure_utc(eval_utc)
    soonest: tuple[float, EconomicEvent] | None = None
    for event in events:
        if event.country.upper() != "USD" or event.impact != "High":
            continue
        event_utc = _ensure_utc(event.scheduled_at_utc)
        minutes_until = (event_utc - now_utc).total_seconds() / 60.0
        if 0 < minutes_until <= alert_minutes and (soonest is None or minutes_until < soonest[0]):
            soonest = (minutes_until, event)
    return soonest[1] if soonest is not None else None


def evaluate_trigger_rules(params: TriggerEvaluationInput) -> TriggerEvaluationResult:
    """Evaluate Scenarios A/B/C & DXY hedge rules with single-fire dedup and weekend silence.

    Priority order:
    1. Scenario C (Hard Invalidation): price <= invalidation_level -> FLAT (overrides A/B/HEDGE)
    2. Scenario A (Breakout): price >= breakout_price -> LONG
    3. Scenario B (Pullback): pullback_low <= price <= pullback_high -> LONG (wait confirm)
    4. HEDGE (Red Team Patch): dxy_price > dxy_hedge_threshold -> REDUCE (50% size cap)
    """
    eval_utc = _ensure_utc(params.evaluated_at)

    if params.playbook_status not in ACTIVE_WATCH_STATUSES:
        return TriggerEvaluationResult(
            evaluated_at=eval_utc,
            silent=True,
            matches=[],
            suppressed_codes=[],
        )

    if params.respect_weekend_closure and is_spot_gold_weekend_closed(eval_utc):
        return TriggerEvaluationResult(
            evaluated_at=eval_utc,
            silent=True,
            matches=[],
            suppressed_codes=[],
        )

    candidates: list[TriggerMatch] = []
    pre_suppressed_codes: list[str] = []
    invalidation_fired = params.current_price <= params.invalidation_level
    lockout_event = is_in_whipsaw_lockout(
        eval_utc=eval_utc,
        events=params.upcoming_high_impact_events,
        before_minutes=params.whipsaw_lockout_before_minutes,
        after_minutes=params.whipsaw_lockout_after_minutes,
    )

    if invalidation_fired:
        candidates.append(
            TriggerMatch(
                playbook_id=params.playbook_id,
                scenario_code="C",
                direction="FLAT",
                trigger_price=params.current_price,
                invalidation_level=params.invalidation_level,
                max_position_size=ZERO.quantize(SIZE_QUANT),
                rule_matched=(
                    f"XAUUSD ({params.current_price:.4f}) <= "
                    f"Hard Invalidation ({params.invalidation_level:.4f})"
                ),
            )
        )
    else:
        if params.current_price >= params.breakout_price:
            if lockout_event is not None:
                pre_suppressed_codes.append("A")
            else:
                candidates.append(
                    TriggerMatch(
                        playbook_id=params.playbook_id,
                        scenario_code="A",
                        direction="LONG",
                        trigger_price=params.current_price,
                        invalidation_level=params.invalidation_level,
                        max_position_size=params.max_position_size,
                        rule_matched=(
                            f"XAUUSD ({params.current_price:.4f}) >= "
                            f"Breakout ({params.breakout_price:.4f})"
                        ),
                    )
                )
        elif params.pullback_low <= params.current_price <= params.pullback_high:
            if lockout_event is not None:
                pre_suppressed_codes.append("B")
            else:
                candidates.append(
                    TriggerMatch(
                        playbook_id=params.playbook_id,
                        scenario_code="B",
                        direction="LONG",
                        trigger_price=params.current_price,
                        invalidation_level=params.invalidation_level,
                        max_position_size=params.max_position_size,
                        rule_matched=(
                            f"XAUUSD ({params.current_price:.4f}) in Pullback Zone "
                            f"({params.pullback_low:.4f}-{params.pullback_high:.4f})"
                        ),
                    )
                )

        if params.dxy_price is not None and params.dxy_price > params.dxy_hedge_threshold:
            reduced_size = (params.max_position_size * HALF).quantize(
                SIZE_QUANT, rounding=ROUND_DOWN
            )
            candidates.append(
                TriggerMatch(
                    playbook_id=params.playbook_id,
                    scenario_code="HEDGE",
                    direction="REDUCE",
                    trigger_price=params.current_price,
                    invalidation_level=params.invalidation_level,
                    max_position_size=reduced_size,
                    rule_matched=(
                        f"DXY ({params.dxy_price:.4f}) > "
                        f"Hedge Threshold ({params.dxy_hedge_threshold:.4f}) -> Cut exposure 50%"
                    ),
                )
            )

        pre_event = find_pre_event_alert(
            eval_utc=eval_utc,
            events=params.upcoming_high_impact_events,
            alert_minutes=params.pre_event_alert_minutes,
        )
        if pre_event is not None:
            reduced_size = (params.max_position_size * HALF).quantize(
                SIZE_QUANT, rounding=ROUND_DOWN
            )
            myt_str = pre_event.scheduled_at_myt.strftime("%H:%M MYT")
            candidates.append(
                TriggerMatch(
                    playbook_id=params.playbook_id,
                    scenario_code="PRE_EVENT_HEDGE",
                    direction="REDUCE",
                    trigger_price=params.current_price,
                    invalidation_level=params.invalidation_level,
                    max_position_size=reduced_size,
                    rule_matched=(
                        f"T-{params.pre_event_alert_minutes}m USD High-Impact Release: "
                        f"{pre_event.title} at {myt_str}"
                    ),
                )
            )

    matches: list[TriggerMatch] = []
    suppressed_codes: list[str] = list(pre_suppressed_codes)

    for candidate in candidates:
        if candidate.scenario_code in params.already_alerted_codes:
            suppressed_codes.append(candidate.scenario_code)
            continue

        last_ts = params.last_triggered_at_by_code.get(candidate.scenario_code)
        if last_ts is not None:
            if params.single_fire_per_playbook:
                suppressed_codes.append(candidate.scenario_code)
                continue
            elapsed = (eval_utc - _ensure_utc(last_ts)).total_seconds()
            if elapsed < params.cooldown_seconds:
                suppressed_codes.append(candidate.scenario_code)
                continue
        matches.append(candidate)

    return TriggerEvaluationResult(
        evaluated_at=eval_utc,
        silent=len(matches) == 0,
        matches=matches,
        suppressed_codes=suppressed_codes,
    )
