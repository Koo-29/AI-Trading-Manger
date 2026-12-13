"""News Analyst generative agent (Structured JSON output via Gemini)."""

from collections.abc import Sequence

from ai_trading_manager.agents.llm_client import GeminiStructuredClient
from ai_trading_manager.schemas.agents import LlmMode, NewsAnalystOutput, SentimentBias
from ai_trading_manager.schemas.calendar import EconomicEvent
from ai_trading_manager.schemas.market import CorrelationPulseOutput
from ai_trading_manager.services.economic_calendar import format_events_for_prompt

NEWS_SYSTEM_PROMPT = (
    "You are an institutional Gold (XAU/USD) News Analyst. "
    "Synthesize macro headlines, economic calendar catalysts, and central bank flows "
    "into concise structured JSON. Never fabricate price levels."
)


async def run_news_agent(
    llm: GeminiStructuredClient,
    pulse: CorrelationPulseOutput,
    headlines_context: list[str] | None = None,
    live_news_digest: str | None = None,
    economic_events: Sequence[EconomicEvent] | None = None,
) -> tuple[NewsAnalystOutput, LlmMode]:
    """Synthesize gold news catalysts from cross-asset pulse, calendar, and news digest."""
    headlines = headlines_context or [
        "Central Bank Gold Reserve Buying",
        "US CPI Print Preview (13:30 UTC)",
        "Geopolitical Safe-Haven Bid",
    ]
    xau_chg = pulse.asset_changes_pct.get("XAUUSD", "0.00")
    dxy_chg = pulse.asset_changes_pct.get("DXY", "0.00")
    calendar_block = (
        f"USD Economic Calendar Today:\n{format_events_for_prompt(economic_events)}\n"
        if economic_events
        else ""
    )
    digest_block = f"Live Grounded News Digest:\n{live_news_digest}\n" if live_news_digest else ""
    user_prompt = (
        f"Trading Date: {pulse.trading_date.isoformat()}\n"
        f"XAU/USD 24h Change: {xau_chg}% | DXY 24h Change: {dxy_chg}%\n"
        f"Regime Anomaly: {pulse.anomaly_label}\n"
        f"{calendar_block}"
        f"{digest_block}"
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
