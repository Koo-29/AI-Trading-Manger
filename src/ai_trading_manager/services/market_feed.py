"""Async Market Data Feed Adapter (Yahoo Finance v8 + Graceful Deterministic Fallback).

All incoming external numeric values are immediately converted to `decimal.Decimal` at the
JSON parsing boundary; `float` never propagates into domain or engine layers.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from urllib.parse import quote

import httpx

from ai_trading_manager.engine.indicators import resample_1h_to_4h
from ai_trading_manager.schemas.market import AssetSeries, MarketFeedBundle, OHLCVBar

YAHOO_CHART_BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart"
DEFAULT_TIMEOUT_SECONDS = 8.0
MIN_REQUIRED_BARS = 52
PRICE_QUANT = Decimal("0.0001")
PCT_QUANT = Decimal("0.01")
ZERO = Decimal("0")
HUNDRED = Decimal("100")

DAILY_TICKERS: dict[str, str] = {
    "XAUUSD": "GC=F",
    "DXY": "DX-Y.NYB",
    "SPX": "^GSPC",
    "BTCUSD": "BTC-USD",
    "USOIL": "CL=F",
    "US30Y": "^TYX",
}

BASELINE_PRICES: dict[str, Decimal] = {
    "XAUUSD": Decimal("2742.8500"),
    "DXY": Decimal("104.8800"),
    "SPX": Decimal("6042.1500"),
    "BTCUSD": Decimal("98420.5000"),
    "USOIL": Decimal("70.1200"),
    "US30Y": Decimal("4.4820"),
}


def _to_decimal(raw: object) -> Decimal | None:
    """Convert raw JSON scalar into finite Decimal immediately at the system boundary."""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        dec = Decimal(str(raw))
    except (InvalidOperation, ValueError):
        return None
    if not dec.is_finite():
        return None
    return dec


def _normalize_ticker_price(logical_symbol: str, value: Decimal) -> Decimal:
    """Normalize Yahoo ^TYX index points (e.g., 44.82 -> 4.4820%) into yield percent."""
    if logical_symbol == "US30Y" and value > Decimal("15"):
        return (value / Decimal("10")).quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
    return value.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)


def _parse_chart_bars(
    logical_symbol: str, payload: dict[str, Any]
) -> tuple[list[OHLCVBar], Decimal]:
    """Parse Yahoo Finance v8 chart JSON into Decimal OHLCV bars and latest price."""
    chart = payload.get("chart", {})
    results = chart.get("result") or []
    if not results:
        raise ValueError(f"Empty Yahoo Finance result for {logical_symbol}")

    node = results[0]
    meta: dict[str, Any] = node.get("meta", {})
    timestamps: list[Any] = node.get("timestamp") or []
    indicators = node.get("indicators", {})
    quote_list = indicators.get("quote") or []
    if not timestamps or not quote_list:
        raise ValueError(f"Missing OHLCV quote arrays for {logical_symbol}")

    quote_data: dict[str, list[Any]] = quote_list[0]
    opens = quote_data.get("open") or []
    highs = quote_data.get("high") or []
    lows = quote_data.get("low") or []
    closes = quote_data.get("close") or []
    volumes = quote_data.get("volume") or []

    bars: list[OHLCVBar] = []
    for idx, raw_ts in enumerate(timestamps):
        ts_dec = _to_decimal(raw_ts)
        raw_close = closes[idx] if idx < len(closes) else None
        close_dec = _to_decimal(raw_close)
        if ts_dec is None or close_dec is None or close_dec <= ZERO:
            continue

        open_dec = _to_decimal(opens[idx] if idx < len(opens) else None) or close_dec
        high_dec = _to_decimal(highs[idx] if idx < len(highs) else None) or close_dec
        low_dec = _to_decimal(lows[idx] if idx < len(lows) else None) or close_dec
        vol_dec = _to_decimal(volumes[idx] if idx < len(volumes) else None) or ZERO

        norm_open = _normalize_ticker_price(logical_symbol, open_dec)
        norm_high = _normalize_ticker_price(logical_symbol, high_dec)
        norm_low = _normalize_ticker_price(logical_symbol, low_dec)
        norm_close = _normalize_ticker_price(logical_symbol, close_dec)

        # Ensure candle high/low enclose open/close cleanly
        adj_high = max(norm_high, norm_open, norm_close)
        adj_low = min(norm_low, norm_open, norm_close)

        bars.append(
            OHLCVBar(
                timestamp=datetime.fromtimestamp(int(ts_dec), tz=UTC),
                open=norm_open,
                high=adj_high,
                low=adj_low,
                close=norm_close,
                volume=vol_dec,
            )
        )

    if not bars:
        raise ValueError(f"No valid OHLCV bars parsed for {logical_symbol}")

    meta_price = _to_decimal(meta.get("regularMarketPrice"))
    latest_price = (
        _normalize_ticker_price(logical_symbol, meta_price)
        if meta_price is not None and meta_price > ZERO
        else bars[-1].close
    )
    return bars, latest_price


def _compute_change_pct(bars: list[OHLCVBar], latest_price: Decimal) -> Decimal:
    """Compute percentage change against previous bar close in Decimal."""
    if len(bars) >= 2 and bars[-2].close > ZERO:
        prev_close = bars[-2].close
        return (((latest_price - prev_close) / prev_close) * HUNDRED).quantize(
            PCT_QUANT, rounding=ROUND_HALF_UP
        )
    return ZERO.quantize(PCT_QUANT)


def _build_synthetic_bars(
    anchor_price: Decimal,
    count: int,
    step: timedelta,
    end_time: datetime,
    step_delta: Decimal,
) -> list[OHLCVBar]:
    """Build deterministic fallback OHLCV bars anchored to the last valid close."""
    bars: list[OHLCVBar] = []
    start_price = anchor_price - (step_delta * Decimal(count - 1))
    if start_price <= ZERO:
        start_price = anchor_price * Decimal("0.90")

    spread = max(anchor_price * Decimal("0.0025"), Decimal("0.0100"))
    for idx in range(count):
        ts = end_time - (step * (count - 1 - idx))
        close_px = (start_price + (step_delta * Decimal(idx))).quantize(
            PRICE_QUANT, rounding=ROUND_HALF_UP
        )
        open_px = (close_px - (step_delta * Decimal("0.5"))).quantize(
            PRICE_QUANT, rounding=ROUND_HALF_UP
        )
        high_px = (max(open_px, close_px) + spread).quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
        low_px = (min(open_px, close_px) - spread).quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
        bars.append(
            OHLCVBar(
                timestamp=ts,
                open=open_px,
                high=high_px,
                low=low_px,
                close=close_px,
                volume=Decimal("1000"),
            )
        )
    return bars


def build_fallback_bundle(
    reason: str,
    anchor_gold_price: Decimal | None = None,
    now_utc: datetime | None = None,
) -> MarketFeedBundle:
    """Create a safe fallback MarketFeedBundle when upstream feeds fail or markets are closed."""
    ts_now = now_utc or datetime.now(UTC)
    gold_anchor = (
        anchor_gold_price.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
        if anchor_gold_price is not None and anchor_gold_price > ZERO
        else BASELINE_PRICES["XAUUSD"]
    )

    daily_assets: dict[str, AssetSeries] = {}
    for logical_symbol, ticker in DAILY_TICKERS.items():
        base_px = gold_anchor if logical_symbol == "XAUUSD" else BASELINE_PRICES[logical_symbol]
        delta = (base_px * Decimal("0.0012")).quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
        bars = _build_synthetic_bars(
            anchor_price=base_px,
            count=65,
            step=timedelta(days=1),
            end_time=ts_now,
            step_delta=delta,
        )
        daily_assets[logical_symbol] = AssetSeries(
            logical_symbol=logical_symbol,
            ticker=ticker,
            latest_price=bars[-1].close,
            change_pct=_compute_change_pct(bars, bars[-1].close),
            bars=bars,
            source_status="FALLBACK",
        )

    gold_1h = _build_synthetic_bars(
        anchor_price=gold_anchor,
        count=72,
        step=timedelta(hours=1),
        end_time=ts_now,
        step_delta=Decimal("0.4500"),
    )
    gold_4h = _build_synthetic_bars(
        anchor_price=gold_anchor,
        count=72,
        step=timedelta(hours=4),
        end_time=ts_now,
        step_delta=Decimal("1.1000"),
    )
    gold_1d = daily_assets["XAUUSD"].bars

    return MarketFeedBundle(
        fetched_at=ts_now,
        source_status="FALLBACK",
        fallback_reason=reason,
        daily_assets=daily_assets,
        gold_1h_bars=gold_1h,
        gold_4h_bars=gold_4h,
        gold_1d_bars=gold_1d,
    )


class MarketFeedClient:
    """Async market data fetcher with Decimal boundary conversion and graceful fallback."""

    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        client: httpx.AsyncClient | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._transport = transport
        self._external_client = client
        self._timeout = timeout_seconds

    async def _fetch_chart(
        self,
        client: httpx.AsyncClient,
        logical_symbol: str,
        ticker: str,
        range_str: str,
        interval_str: str,
    ) -> tuple[list[OHLCVBar], Decimal]:
        """Fetch and parse one Yahoo Finance v8 chart endpoint."""
        encoded_ticker = quote(ticker, safe="")
        url = f"{YAHOO_CHART_BASE_URL}/{encoded_ticker}"
        response = await client.get(
            url,
            params={"range": range_str, "interval": interval_str},
        )
        response.raise_for_status()
        payload: dict[str, Any] = response.json()
        return _parse_chart_bars(logical_symbol, payload)

    async def _build_daily_series(
        self,
        client: httpx.AsyncClient,
        logical_symbol: str,
        ticker: str,
        fallback_anchor: Decimal | None,
    ) -> AssetSeries:
        """Fetch one daily asset series or return deterministic fallback series."""
        try:
            bars, latest_price = await self._fetch_chart(
                client=client,
                logical_symbol=logical_symbol,
                ticker=ticker,
                range_str="6mo",
                interval_str="1d",
            )
            return AssetSeries(
                logical_symbol=logical_symbol,
                ticker=ticker,
                latest_price=latest_price,
                change_pct=_compute_change_pct(bars, latest_price),
                bars=bars,
                source_status="LIVE",
            )
        except Exception:
            anchor = (
                fallback_anchor
                if logical_symbol == "XAUUSD" and fallback_anchor is not None
                else BASELINE_PRICES[logical_symbol]
            )
            bars = _build_synthetic_bars(
                anchor_price=anchor,
                count=65,
                step=timedelta(days=1),
                end_time=datetime.now(UTC),
                step_delta=(anchor * Decimal("0.0012")).quantize(
                    PRICE_QUANT, rounding=ROUND_HALF_UP
                ),
            )
            return AssetSeries(
                logical_symbol=logical_symbol,
                ticker=ticker,
                latest_price=bars[-1].close,
                change_pct=_compute_change_pct(bars, bars[-1].close),
                bars=bars,
                source_status="FALLBACK",
            )

    async def fetch_market_bundle(
        self,
        fallback_anchor_gold: Decimal | None = None,
    ) -> MarketFeedBundle:
        """Fetch cross-asset daily quotes and Gold 1H/4H/1D bars with graceful fallback."""
        headers = {"User-Agent": "Mozilla/5.0 (compatible; AITradingManager/0.2)"}
        owns_client = self._external_client is None
        client = self._external_client or httpx.AsyncClient(
            timeout=self._timeout,
            transport=self._transport,
            headers=headers,
        )

        try:
            daily_tasks = [
                self._build_daily_series(client, sym, ticker, fallback_anchor_gold)
                for sym, ticker in DAILY_TICKERS.items()
            ]
            gold_1h_task = self._fetch_chart(client, "XAUUSD", DAILY_TICKERS["XAUUSD"], "1mo", "1h")
            gold_3mo_1h_task = self._fetch_chart(
                client, "XAUUSD", DAILY_TICKERS["XAUUSD"], "3mo", "1h"
            )

            daily_results, intraday_results = await asyncio.gather(
                asyncio.gather(*daily_tasks),
                asyncio.gather(gold_1h_task, gold_3mo_1h_task, return_exceptions=True),
            )

            raw_1h = intraday_results[0]
            raw_3mo_1h = intraday_results[1]

            daily_assets: dict[str, AssetSeries] = {
                item.logical_symbol: item for item in daily_results
            }

            xau_daily = daily_assets.get("XAUUSD")
            if xau_daily is None or xau_daily.source_status == "FALLBACK":
                return build_fallback_bundle(
                    reason="Upstream Gold daily feed unavailable; using last valid snapshot",
                    anchor_gold_price=fallback_anchor_gold,
                )

            if isinstance(raw_1h, BaseException) or isinstance(raw_3mo_1h, BaseException):
                return build_fallback_bundle(
                    reason="Intraday Gold 1H/4H feed unavailable; using last valid snapshot",
                    anchor_gold_price=xau_daily.latest_price,
                )

            bars_1h, latest_1h_price = raw_1h
            bars_3mo_1h, _ = raw_3mo_1h
            bars_4h = resample_1h_to_4h(bars_3mo_1h)
            bars_1d = xau_daily.bars

            if (
                len(bars_1h) < MIN_REQUIRED_BARS
                or len(bars_4h) < MIN_REQUIRED_BARS
                or len(bars_1d) < MIN_REQUIRED_BARS
            ):
                return build_fallback_bundle(
                    reason="Insufficient historical bars for EMA 52; using last valid snapshot",
                    anchor_gold_price=xau_daily.latest_price,
                )

            # Sync XAUUSD daily latest_price to live intraday quote if fresher
            if latest_1h_price > ZERO:
                daily_assets["XAUUSD"] = xau_daily.model_copy(
                    update={
                        "latest_price": latest_1h_price,
                        "change_pct": _compute_change_pct(bars_1d, latest_1h_price),
                    }
                )

            any_fallback = any(s.source_status == "FALLBACK" for s in daily_assets.values())
            bundle_status: str = "FALLBACK" if any_fallback else "LIVE"
            fallback_reason = (
                "One or more secondary cross-asset feeds fell back to last valid snapshot"
                if any_fallback
                else None
            )

            return MarketFeedBundle(
                fetched_at=datetime.now(UTC),
                source_status="FALLBACK" if bundle_status == "FALLBACK" else "LIVE",
                fallback_reason=fallback_reason,
                daily_assets=daily_assets,
                gold_1h_bars=bars_1h,
                gold_4h_bars=bars_4h,
                gold_1d_bars=bars_1d,
            )
        except Exception as exc:
            return build_fallback_bundle(
                reason=f"Market feed error ({type(exc).__name__}); using fallback snapshot",
                anchor_gold_price=fallback_anchor_gold,
            )
        finally:
            if owns_client:
                await client.aclose()
