"""Strategist generative agent synthesizing daily If-Then A/B/C playbook."""

from collections.abc import Sequence
from decimal import Decimal

from ai_trading_manager.agents.llm_client import GeminiStructuredClient
from ai_trading_manager.db.models.workflow import LessonLearnedRule
from ai_trading_manager.engine.risk_engine import RiskCalibrationResult
from ai_trading_manager.schemas.agents import (
    LlmMode,
    MacroAnalystOutput,
    NewsAnalystOutput,
    RedTeamAuditOutput,
    SentimentAnalystOutput,
    StrategistPlaybookOutput,
    StrategistScenario,
)
from ai_trading_manager.schemas.calendar import EconomicEvent
from ai_trading_manager.schemas.market import CorrelationPulseOutput, MultiTimeframeChartOutput
from ai_trading_manager.services.economic_calendar import format_events_for_prompt

STRATEGIST_SYSTEM_PROMPT = (
    "You are the Lead XAU/USD Strategist. Synthesize deterministic Market Pulse, Chart Engine "
    "(multi-TF MACD zero-line/divergence + EMA 52), RiskEngine limits, News, Macro, Sentiment, "
    "and active Lessons Learned rules into a structured If-Then Playbook (Scenarios A, B, C, "
    "plus HEDGE branches when required). You must respect deterministic RiskEngine invalidation "
    "and max position size limits."
)


async def run_strategist_agent(
    llm: GeminiStructuredClient,
    pulse: CorrelationPulseOutput,
    chart: MultiTimeframeChartOutput,
    risk: RiskCalibrationResult,
    news: NewsAnalystOutput,
    macro: MacroAnalystOutput,
    sentiment: SentimentAnalystOutput,
    active_lessons: list[LessonLearnedRule],
    red_team_feedback: RedTeamAuditOutput | None = None,
    revision_round: int = 1,
    live_news_digest: str | None = None,
    economic_events: Sequence[EconomicEvent] | None = None,
) -> tuple[StrategistPlaybookOutput, LlmMode]:
    """Generate or revise Today's Playbook · Gold with Scenarios A/B/C and hedges."""
    lessons_block = (
        "\n".join(
            f"- [Lesson #{item.id}] ({item.category}, weight={item.confidence_weight}): "
            f"{item.rule_text}"
            for item in active_lessons
        )
        or "- None active yet."
    )
    feedback_block = "None (Initial Draft)"
    if red_team_feedback is not None:
        feedback_block = (
            f"Verdict: {red_team_feedback.verdict}\n"
            f"Bear Case: {red_team_feedback.bear_case_summary}\n"
            f"Flaws: {red_team_feedback.flaws}\n"
            f"Required Hedges: {red_team_feedback.required_hedges}"
        )

    tf_1h = chart.timeframes["1H"]
    tf_4h = chart.timeframes["4H"]
    tf_1d = chart.timeframes["Daily"]
    spot_px = pulse.asset_prices.get("XAUUSD", tf_4h.latest_close)

    confluence_line = (
        f"18-TF Tiered Resonance: {chart.confluence_summary}\n" if chart.confluence_summary else ""
    )
    calendar_block = (
        f"USD Economic Calendar Today:\n{format_events_for_prompt(economic_events)}\n"
        if economic_events
        else ""
    )
    digest_block = f"Live Grounded News Digest:\n{live_news_digest}\n" if live_news_digest else ""
    user_prompt = (
        f"Revision Round: {revision_round}\n"
        f"Spot XAU/USD: {spot_px:.4f} | Anomaly: {pulse.anomaly_label}\n"
        f"Chart 1H: {tf_1h.macd.summary_label}, EMA52={tf_1h.ema_52:.4f}\n"
        f"Chart 4H: {tf_4h.macd.summary_label}, EMA52={tf_4h.ema_52:.4f}\n"
        f"Chart Daily: {tf_1d.macd.summary_label}, EMA52={tf_1d.ema_52:.4f}\n"
        f"{confluence_line}"
        f"{calendar_block}"
        f"{digest_block}"
        f"Deterministic RiskEngine Floor: Invalidation={risk.invalidation_level:.4f}, "
        f"MaxSize={risk.max_position_size:.4f} oz, ATR(14)={risk.atr_14:.4f}\n"
        f"News ({news.bias}): {news.catalysts}\n"
        f"Macro ({macro.bias}): {macro.regime_tag}, 30Y={macro.ust_30y_yield_pct}\n"
        f"Sentiment ({sentiment.bias}): {sentiment.price_in_label}\n"
        f"Active Lessons Learned:\n{lessons_block}\n"
        f"Prior Red Team Feedback:\n{feedback_block}\n"
        "Return StrategistPlaybookOutput JSON."
    )

    def _fallback() -> StrategistPlaybookOutput:
        applied_ids = [item.id for item in active_lessons]
        label_4h = tf_4h.macd.summary_label
        formatted_4h = label_4h if label_4h.startswith("4H") else f"4H {label_4h}"
        scenarios = [
            StrategistScenario(
                code="A",
                title="[A] Breakout — Hold Key Level -> Trend Long",
                condition=f"XAU/USD >= {chart.breakout_level:.4f} ({formatted_4h})",
                action="LONG",
                trigger_price=chart.breakout_level,
                target_price=chart.target_level,
                confirmation_note=f"4H close above {chart.breakout_level:.4f}",
            ),
            StrategistScenario(
                code="B",
                title="[B] Pullback — Hold Support -> Wait Confirmation",
                condition=(
                    f"Retest EMA 52 zone {chart.pullback_low:.4f} – {chart.pullback_high:.4f}"
                ),
                action="WAIT_CONFIRM",
                trigger_price=chart.pullback_high,
                confirmation_note=f"1H bullish close above EMA 52 ({tf_1h.ema_52:.4f})",
            ),
            StrategistScenario(
                code="C",
                title="[C] Breakdown — Break Invalidation -> Stand Aside",
                condition=f"Break below RiskEngine invalidation {risk.invalidation_level:.4f}",
                action="FLAT",
                trigger_price=risk.invalidation_level,
                confirmation_note="No Trade / Exit All Longs",
            ),
        ]
        hedge_rules: list[str] = []
        if red_team_feedback is not None and red_team_feedback.required_hedges:
            hedge_text = red_team_feedback.required_hedges[0]
            hedge_rules.append(hedge_text)
            scenarios.append(
                StrategistScenario(
                    code="HEDGE",
                    title="[+] Hedge Patch — DXY Strength -> Reduce Size 50%",
                    condition=hedge_text,
                    action="REDUCE",
                    trigger_price=Decimal("105.2000"),
                    confirmation_note="Mandatory Red Team loop patch",
                    added_by=f"Added by Red Team Loop · Round {max(1, revision_round - 1)}",
                )
            )
        return StrategistPlaybookOutput(
            thesis_summary=(
                f"{macro.regime_tag}; {formatted_4h} MACD anchored by EMA 52 ({tf_4h.ema_52:.4f})."
            ),
            scenarios=scenarios,
            proposed_invalidation_level=risk.invalidation_level,
            proposed_max_position_size=risk.max_position_size,
            hedge_rules=hedge_rules,
            applied_lesson_ids=applied_ids,
        )

    return await llm.generate_structured(
        agent_name="agents/strategist",
        system_prompt=STRATEGIST_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=StrategistPlaybookOutput,
        fallback_factory=_fallback,
    )
