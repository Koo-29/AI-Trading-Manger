"""Adversarial Red Team Agent auditing playbook drafts against Bear Case & Past Lessons."""

from ai_trading_manager.agents.llm_client import GeminiStructuredClient
from ai_trading_manager.db.models.workflow import LessonLearnedRule
from ai_trading_manager.schemas.agents import (
    LlmMode,
    RedTeamAuditOutput,
    StrategistPlaybookOutput,
)
from ai_trading_manager.schemas.market import CorrelationPulseOutput, MultiTimeframeChartOutput

RED_TEAM_SYSTEM_PROMPT = (
    "You are the Adversarial Red Team Risk Auditor for Gold (XAU/USD). "
    "Force a contrarian Bear Case perspective using cross-asset anomalies and historical "
    "Lessons Learned. Reject any draft playbook missing explicit contingency hedges when "
    "cross-asset regime anomalies exist; otherwise return APPROVED."
)


async def run_red_team_agent(
    llm: GeminiStructuredClient,
    draft: StrategistPlaybookOutput,
    pulse: CorrelationPulseOutput,
    chart: MultiTimeframeChartOutput,
    active_lessons: list[LessonLearnedRule],
    revision_round: int = 1,
) -> tuple[RedTeamAuditOutput, LlmMode]:
    """Audit a Strategist draft playbook and return APPROVED or REJECTED with required hedges."""
    lessons_block = (
        "\n".join(
            f"- [Lesson #{item.id}] ({item.category}): {item.rule_text}" for item in active_lessons
        )
        or "- None active yet."
    )
    confluence_line = (
        f"18-TF Tiered Resonance: {chart.confluence_summary}\n" if chart.confluence_summary else ""
    )
    user_prompt = (
        f"Revision Round: {revision_round}\n"
        f"Cross-Asset Anomaly: {pulse.anomaly_detected} | Tags: {pulse.anomaly_tags}\n"
        f"XAU×DXY Corr: {pulse.corr_xau_dxy:.4f} | 4H EMA52: {chart.timeframes['4H'].ema_52:.4f}\n"
        f"{confluence_line}"
        f"Draft Thesis: {draft.thesis_summary}\n"
        f"Draft Scenarios: {[s.model_dump(mode='json') for s in draft.scenarios]}\n"
        f"Draft Hedge Rules: {draft.hedge_rules}\n"
        f"Historical Lessons Learned:\n{lessons_block}\n"
        "Return RedTeamAuditOutput JSON."
    )

    def _fallback() -> RedTeamAuditOutput:
        has_hedge = any(s.code == "HEDGE" for s in draft.scenarios) or len(draft.hedge_rules) > 0
        lesson_ids = [item.id for item in active_lessons]
        if pulse.anomaly_detected and not has_hedge:
            return RedTeamAuditOutput(
                verdict="REJECTED",
                bear_case_summary=(
                    f"Cross-asset anomaly ({', '.join(pulse.anomaly_tags)}) warns that sudden DXY "
                    "strength could trigger a sharp liquidity sweep below 4H EMA 52."
                ),
                flaws=[
                    "Missing explicit DXY spike size-reduction hedge branch under anomaly regime."
                ],
                required_hedges=["If DXY > 105.2000 -> Cut exposure 50%"],
                referenced_lesson_ids=lesson_ids,
            )
        return RedTeamAuditOutput(
            verdict="APPROVED",
            bear_case_summary=(
                "Bear case risk is bounded by deterministic invalidation and DXY hedge coverage."
            ),
            flaws=[],
            required_hedges=list(draft.hedge_rules),
            referenced_lesson_ids=lesson_ids,
        )

    return await llm.generate_structured(
        agent_name="agents/red_team",
        system_prompt=RED_TEAM_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=RedTeamAuditOutput,
        fallback_factory=_fallback,
    )
