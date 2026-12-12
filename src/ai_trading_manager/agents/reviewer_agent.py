"""Next-Day Post-Mortem Reviewer Agent distilling cross-day Lessons Learned rules."""

from decimal import Decimal

from ai_trading_manager.agents.llm_client import GeminiStructuredClient
from ai_trading_manager.db.models.workflow import DailyPlaybook, TriggerEvent
from ai_trading_manager.schemas.agents import (
    LessonCandidateDTO,
    LlmMode,
    ReviewerPostMortemOutput,
)

REVIEWER_SYSTEM_PROMPT = (
    "You are the Post-Mortem Trading Reviewer. Audit the prior day's XAU/USD playbook and "
    "trigger executions against actual OHLC price action. Evaluate thesis accuracy (1-5), "
    "entry timing, sizing exposure, execution deviation, and psychological biases "
    "(e.g., FOMO, LOSS_AVERSION), and distill concise actionable rules for tomorrow."
)


async def run_reviewer_agent(
    llm: GeminiStructuredClient,
    playbook: DailyPlaybook,
    trigger_events: list[TriggerEvent],
    actual_open: Decimal,
    actual_high: Decimal,
    actual_low: Decimal,
    actual_close: Decimal,
    notes: str | None = None,
) -> tuple[ReviewerPostMortemOutput, LlmMode]:
    """Audit prior playbook outcomes against actual OHLC range and distill new rules."""
    events_summary = [
        {
            "scenario": ev.scenario_code,
            "direction": ev.direction,
            "trigger_price": f"{ev.trigger_price:.4f}",
            "rule": ev.rule_matched,
        }
        for ev in trigger_events
    ]
    user_prompt = (
        f"Playbook #{playbook.id} ({playbook.trading_date.isoformat()}) | "
        f"Status: {playbook.status}\n"
        f"Planned Spot: {playbook.spot_price:.4f} | Breakout: {playbook.breakout_price:.4f} | "
        f"Target: {playbook.target_price:.4f} | Invalidation: {playbook.invalidation_level}\n"
        f"Actual OHLC: O={actual_open:.4f}, H={actual_high:.4f}, "
        f"L={actual_low:.4f}, C={actual_close:.4f}\n"
        f"Triggered Events: {events_summary}\n"
        f"Trader Notes: {notes or 'None'}\n"
        "Return ReviewerPostMortemOutput JSON."
    )

    def _fallback() -> ReviewerPostMortemOutput:
        inv = playbook.invalidation_level or Decimal("0")
        broke_invalidation = inv > Decimal("0") and actual_low <= inv
        hit_target = actual_high >= playbook.target_price

        if hit_target and not broke_invalidation:
            score = 5
            bias_list = ["DISCIPLINED_EXECUTION"]
            lesson = LessonCandidateDTO(
                category="TIMING",
                rule_text=(
                    "Confirm 4H MACD zero-line alignment before scaling into breakout triggers."
                ),
                confidence_weight=4,
            )
            timing = "Breakout and target captured within planned invalidation."
        elif broke_invalidation:
            score = 2
            bias_list = ["LOSS_AVERSION"]
            lesson = LessonCandidateDTO(
                category="PSYCHOLOGY",
                rule_text=(
                    "Honor hard invalidation immediately on stop breach; avoid hope-holding."
                ),
                confidence_weight=5,
            )
            timing = "Price swept hard invalidation level before reversing."
        else:
            score = 4
            bias_list = ["FOMO_GUARDED"]
            lesson = LessonCandidateDTO(
                category="SIZING",
                rule_text=("Maintain 50% size reduction hedge whenever DXY breaks key resistance."),
                confidence_weight=4,
            )
            timing = "Range-bound session; wait for clean confirmation close above EMA 52."

        return ReviewerPostMortemOutput(
            summary=(
                f"Audited Playbook #{playbook.id} against OHLC "
                f"[{actual_low:.4f} - {actual_high:.4f}], close {actual_close:.4f}."
            ),
            thesis_accuracy_score=score,
            timing_assessment=timing,
            sizing_assessment=(
                "RiskEngine capped exposure at "
                f"{playbook.max_position_size or Decimal('0'):.4f} oz."
            ),
            execution_deviation=notes or "No unapproved execution deviation logged.",
            psychological_biases=bias_list,
            new_lessons=[lesson],
        )

    return await llm.generate_structured(
        agent_name="agents/reviewer",
        system_prompt=REVIEWER_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=ReviewerPostMortemOutput,
        fallback_factory=_fallback,
    )
