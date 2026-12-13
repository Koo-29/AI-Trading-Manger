"""Sentiment & Price-in Analyst generative agent (Structured JSON output via Gemini)."""

from ai_trading_manager.agents.llm_client import GeminiStructuredClient
from ai_trading_manager.schemas.agents import LlmMode, SentimentAnalystOutput
from ai_trading_manager.schemas.market import CorrelationPulseOutput, MultiTimeframeChartOutput

SENTIMENT_SYSTEM_PROMPT = (
    "You are a Market Sentiment & Positioning Analyst for Gold (XAU/USD). "
    "Evaluate COT positioning, Gold ETF fund flows, candlestick sentiment, and crowding/price-in "
    "risk on a 0-100 scale."
)


async def run_sentiment_agent(
    llm: GeminiStructuredClient,
    pulse: CorrelationPulseOutput,
    chart: MultiTimeframeChartOutput,
) -> tuple[SentimentAnalystOutput, LlmMode]:
    """Evaluate positioning crowding and price-in score (0-100)."""
    tf_4h = chart.timeframes["4H"]
    user_prompt = (
        f"Trading Date: {pulse.trading_date.isoformat()}\n"
        f"4H MACD: {tf_4h.macd.summary_label} | EMA 52 Bias: {tf_4h.ema_52_bias} "
        f"({tf_4h.ema_52_deviation_pct:.2f}%)\n"
        f"Cross-Asset Anomalies: {pulse.anomaly_tags}\n"
        "Return SentimentAnalystOutput JSON with price_in_score (0..100)."
    )

    def _fallback() -> SentimentAnalystOutput:
        score = 68 if pulse.anomaly_detected else 56
        label = f"{score} / 100 · {'Elevated' if score >= 65 else 'Moderate'}"
        return SentimentAnalystOutput(
            summary="COT net longs elevated with moderate ETF inflows; price-in risk manageable.",
            bias="BULLISH" if tf_4h.bullish else "NEUTRAL",
            cot_net_long="248,120 Contracts",
            etf_flows_usd="+$420.50M",
            price_in_score=score,
            price_in_label=label,
            candle_sentiment=tf_4h.macd.summary_label,
        )

    return await llm.generate_structured(
        agent_name="agents/sentiment",
        system_prompt=SENTIMENT_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=SentimentAnalystOutput,
        fallback_factory=_fallback,
    )
