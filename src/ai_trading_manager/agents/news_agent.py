"""News Analyst generative agent (Structured JSON output via Gemini)."""

from ai_trading_manager.agents.llm_client import GeminiStructuredClient
from ai_trading_manager.schemas.agents import LlmMode, NewsAnalystOutput, SentimentBias
from ai_trading_manager.schemas.market import CorrelationPulseOutput

NEWS_SYSTEM_PROMPT = (
    "You are an institutional Gold (XAU/USD) News Analyst. "
    "Synthesize macro headlines, economic calendar catalysts, and central bank flows "
    "into concise structured JSON. Never fabricate price levels."
)


async def run_news_agent(
    llm: GeminiStructuredClient,
    pulse: CorrelationPulseOutput,
    headlines_context: list[str] | None = None,
) -> tuple[NewsAnalystOutput, LlmMode]:
    """Synthesize gold news catalysts from cross-asset pulse and optional headline context."""
    headlines = headlines_context or [
        "Central Bank Gold Reserve Buying",
        "US CPI Print Preview (13:30 UTC)",
        "Geopolitical Safe-Haven Bid",
    ]
    xau_chg = pulse.asset_changes_pct.get("XAUUSD", "0.00")
    dxy_chg = pulse.asset_changes_pct.get("DXY", "0.00")
    user_prompt = (
        f"Trading Date: {pulse.trading_date.isoformat()}\n"
        f"XAU/USD 24h Change: {xau_chg}% | DXY 24h Change: {dxy_chg}%\n"
        f"Regime Anomaly: {pulse.anomaly_label}\n"
        f"Headlines Context: {headlines}\n"
        "Return NewsAnalystOutput JSON with summary, bias (BULLISH/BEARISH/NEUTRAL), and catalysts."
    )

    def _fallback() -> NewsAnalystOutput:
        bias: SentimentBias = (
            "BULLISH" if pulse.asset_changes_pct.get("XAUUSD", 0) >= 0 else "BEARISH"
        )
        return NewsAnalystOutput(
            summary=f"Extracted {len(headlines)} key catalysts under {pulse.anomaly_label}.",
            bias=bias,
            catalysts=headlines,
        )

    return await llm.generate_structured(
        agent_name="agents/news",
        system_prompt=NEWS_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=NewsAnalystOutput,
        fallback_factory=_fallback,
    )
