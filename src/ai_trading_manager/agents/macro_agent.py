"""Macro Analyst generative agent (Structured JSON output via Gemini)."""

from decimal import Decimal

from ai_trading_manager.agents.llm_client import GeminiStructuredClient
from ai_trading_manager.schemas.agents import LlmMode, MacroAnalystOutput, SentimentBias
from ai_trading_manager.schemas.market import CorrelationPulseOutput

MACRO_SYSTEM_PROMPT = (
    "You are an institutional Macro Strategist specializing in Gold (XAU/USD), "
    "US 30-Year Treasury yields, rate futures probabilities, and DXY regimes. "
    "Classify whether current moves reflect a short-term safe-haven impulse or a macro shift."
)


async def run_macro_agent(
    llm: GeminiStructuredClient,
    pulse: CorrelationPulseOutput,
    us30y_yield: Decimal | None = None,
) -> tuple[MacroAnalystOutput, LlmMode]:
    """Assess 30Y US Treasury yield, rate-cut odds, and DXY macro regime."""
    yield_str = f"{us30y_yield:.4f}%" if us30y_yield is not None else "4.4820%"
    dxy_px = pulse.asset_prices.get("DXY", Decimal("104.8800"))
    user_prompt = (
        f"Trading Date: {pulse.trading_date.isoformat()}\n"
        f"30Y US Treasury Yield: {yield_str}\n"
        f"DXY Spot: {dxy_px:.4f} | XAU×DXY Corr: {pulse.corr_xau_dxy:.4f}\n"
        f"Anomaly Tags: {pulse.anomaly_tags}\n"
        "Return MacroAnalystOutput JSON."
    )

    def _fallback() -> MacroAnalystOutput:
        regime = (
            "Macro Narrative Shift"
            if "GOLD_DXY_CO_RALLY" in pulse.anomaly_tags
            or "GOLD_DXY_CO_SELLOFF" in pulse.anomaly_tags
            else "Rates-Driven Equilibrium"
        )
        bias: SentimentBias = (
            "BULLISH" if pulse.asset_changes_pct.get("XAUUSD", Decimal("0")) >= 0 else "NEUTRAL"
        )
        return MacroAnalystOutput(
            summary=f"30Y UST at {yield_str} with DXY {dxy_px:.4f}; regime classified as {regime}.",
            bias=bias,
            ust_30y_yield_pct=yield_str,
            rate_cut_prob_pct="68.50%",
            regime_tag=regime,
        )

    return await llm.generate_structured(
        agent_name="agents/macro",
        system_prompt=MACRO_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=MacroAnalystOutput,
        fallback_factory=_fallback,
    )
