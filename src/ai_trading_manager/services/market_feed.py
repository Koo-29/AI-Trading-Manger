"""Async Market Data Feed Adapter (Yahoo Finance v8 + Graceful Deterministic Fallback).

All incoming external numeric values are immediately converted to `decimal.Decimal` at the
JSON parsing boundary; `float` never propagates into domain or engine layers.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from urllib.parse import quote

import httpx

from ai_trading_manager.core.config import get_settings
from ai_trading_manager.engine.indicators import resample_1h_to_4h
from ai_trading_manager.schemas.market import AssetSeries, MarketFeedBundle, OHLCVBar

logger = logging.getLogger(__name__)

YAHOO_CHART_BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart"
TWELVEDATA_SPOT_SYMBOL = "XAU/USD"
TWELVEDATA_15M_OUTPUTSIZE = 450
TWELVEDATA_1H_OUTPUTSIZE = 720
TWELVEDATA_1D_OUTPUTSIZE = 500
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

NON_GOLD_DAILY_TICKERS: dict[str, str] = {
    sym: ticker for sym, ticker in DAILY_TICKERS.items() if sym != "XAUUSD"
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


def _parse_twelvedata_timestamp(raw: object) -> datetime:
    """Parse a Twelve Data UTC datetime string into an aware UTC datetime."""
    if raw is None:
        raise ValueError("Missing Twelve Data bar datetime")
    text = str(raw).strip()
    if not text:
        raise ValueError("Empty Twelve Data bar datetime")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _parse_twelvedata_time_series(payload: dict[str, Any]) -> list[OHLCVBar]:
    """Parse Twelve Data /time_series JSON directly into ascending Decimal OHLCV bars."""
    if str(payload.get("status", "")).lower() == "error":
        msg = payload.get("message") or payload.get("code") or "unknown error"
        raise ValueError(f"Twelve Data API error: {msg}")

    raw_values = payload.get("values")
    if not isinstance(raw_values, list) or not raw_values:
        raise ValueError("Twelve Data /time_series returned empty values")

    bars: list[OHLCVBar] = []
    for row in raw_values:
        if not isinstance(row, dict):
            continue
        close_dec = _to_decimal(row.get("close"))
        if close_dec is None or close_dec <= ZERO:
            continue

        ts = _parse_twelvedata_timestamp(row.get("datetime"))
        open_dec = _to_decimal(row.get("open")) or close_dec
        high_dec = _to_decimal(row.get("high")) or close_dec
        low_dec = _to_decimal(row.get("low")) or close_dec
        vol_dec = _to_decimal(row.get("volume")) or ZERO

        norm_open = open_dec.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
        norm_high = high_dec.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
        norm_low = low_dec.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
        norm_close = close_dec.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)

        bars.append(
            OHLCVBar(
                timestamp=ts,
                open=norm_open,
                high=max(norm_high, norm_open, norm_close),
                low=min(norm_low, norm_open, norm_close),
                close=norm_close,
                volume=vol_dec,
            )
        )

    if not bars:
        raise ValueError("No valid OHLCV bars parsed from Twelve Data /time_series")

    bars.sort(key=lambda bar: bar.timestamp)
    return bars


def _parse_twelvedata_price(payload: dict[str, Any]) -> Decimal:
    """Parse Twelve Data /price JSON directly into quantized Decimal."""
    if str(payload.get("status", "")).lower() == "error":
        msg = payload.get("message") or payload.get("code") or "unknown error"
        raise ValueError(f"Twelve Data /price error: {msg}")
    price_dec = _to_decimal(payload.get("price"))
    if price_dec is None or price_dec <= ZERO:
        raise ValueError("Invalid spot price returned by Twelve Data /price")
    return price_dec.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)


def _build_synthetic_bars(
    anchor_price: Decimal,
    count: int,
    step: timedelta,
    end_time: datetime,
    step_delta: Decimal,
    *,
    weekdays_only: bool = False,
) -> list[OHLCVBar]:
    """Build deterministic fallback OHLCV bars anchored to the last valid close."""
    timestamps: list[datetime] = []
    cursor = end_time
    if not weekdays_only:
        timestamps = [end_time - (step * (count - 1 - idx)) for idx in range(count)]
    else:
        while len(timestamps) < count:
            if cursor.astimezone(UTC).weekday() < 5:
                timestamps.append(cursor)
            cursor = cursor - step
        timestamps.reverse()

    bars: list[OHLCVBar] = []
    start_price = anchor_price - (step_delta * Decimal(count - 1))
    if start_price <= ZERO:
        start_price = anchor_price * Decimal("0.90")

    spread = max(anchor_price * Decimal("0.0025"), Decimal("0.0100"))
    for idx, ts in enumerate(timestamps):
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
        daily_count = TWELVEDATA_1D_OUTPUTSIZE if logical_symbol == "XAUUSD" else 65
        step_factor = Decimal("0.0003") if logical_symbol == "XAUUSD" else Decimal("0.0012")
        delta = max(
            (base_px * step_factor).quantize(PRICE_QUANT, rounding=ROUND_HALF_UP),
            Decimal("0.0100"),
        )
        bars = _build_synthetic_bars(
            anchor_price=base_px,
            count=daily_count,
            step=timedelta(days=1),
            end_time=ts_now,
            step_delta=delta,
            weekdays_only=(logical_symbol == "XAUUSD"),
        )
        daily_assets[logical_symbol] = AssetSeries(
            logical_symbol=logical_symbol,
            ticker=ticker,
            latest_price=bars[-1].close,
            change_pct=_compute_change_pct(bars, bars[-1].close),
            bars=bars,
            source_status="FALLBACK",
        )

    gold_15m = _build_synthetic_bars(
        anchor_price=gold_anchor,
        count=TWELVEDATA_15M_OUTPUTSIZE,
        step=timedelta(minutes=15),
        end_time=ts_now,
        step_delta=Decimal("0.0800"),
    )
    gold_1h = _build_synthetic_bars(
        anchor_price=gold_anchor,
        count=TWELVEDATA_1H_OUTPUTSIZE,
        step=timedelta(hours=1),
        end_time=ts_now,
        step_delta=Decimal("0.1500"),
    )
    gold_4h = resample_1h_to_4h(gold_1h)
    gold_1d = daily_assets["XAUUSD"].bars

    return MarketFeedBundle(
        fetched_at=ts_now,
        source_status="FALLBACK",
        fallback_reason=reason,
        daily_assets=daily_assets,
        gold_15m_bars=gold_15m,
        gold_1h_bars=gold_1h,
        gold_4h_bars=gold_4h,
        gold_1d_bars=gold_1d,
    )


class MarketFeedClient:
    """Async market data fetcher supporting Twelve Data spot XAU/USD + Yahoo fallback."""

    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        client: httpx.AsyncClient | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        twelvedata_api_key: str | None = None,
        twelvedata_base_url: str | None = None,
    ) -> None:
        settings = get_settings()
        self._transport = transport
        self._external_client = client
        self._timeout = timeout_seconds

        raw_key = (
            twelvedata_api_key
            if twelvedata_api_key is not None
            else settings.resolved_twelvedata_api_key
        )
        cleaned_key = raw_key.strip() if raw_key is not None else None
        self._twelvedata_api_key: str | None = cleaned_key or None

        raw_base = (
            twelvedata_base_url if twelvedata_base_url is not None else settings.twelvedata_base_url
        )
        self._twelvedata_base_url = raw_base.rstrip("/")

    def _acquire_client(self) -> tuple[httpx.AsyncClient, bool]:
        """Return an async HTTP client and whether this call owns its lifecycle."""
        if self._external_client is not None:
            return self._external_client, False
        headers = {"User-Agent": "Mozilla/5.0 (compatible; AITradingManager/0.2)"}
        client = httpx.AsyncClient(
            timeout=self._timeout,
            transport=self._transport,
            headers=headers,
        )
        return client, True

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

    async def _fetch_twelvedata_time_series(
        self,
        client: httpx.AsyncClient,
        interval: str,
        outputsize: int,
    ) -> list[OHLCVBar]:
        """Fetch and parse spot XAU/USD OHLC bars from Twelve Data /time_series."""
        if not self._twelvedata_api_key:
            raise ValueError("TWELVEDATA_API_KEY is not configured")
        url = f"{self._twelvedata_base_url}/time_series"
        response = await client.get(
            url,
            params={
                "symbol": TWELVEDATA_SPOT_SYMBOL,
                "interval": interval,
                "outputsize": str(outputsize),
                "order": "ASC",
                "timezone": "UTC",
                "apikey": self._twelvedata_api_key,
            },
        )
        response.raise_for_status()
        payload: dict[str, Any] = response.json()
        return _parse_twelvedata_time_series(payload)

    async def _fetch_twelvedata_spot_price(self, client: httpx.AsyncClient) -> Decimal:
        """Fetch real-time spot XAU/USD quote from Twelve Data /price (1 credit)."""
        if not self._twelvedata_api_key:
            raise ValueError("TWELVEDATA_API_KEY is not configured")
        url = f"{self._twelvedata_base_url}/price"
        response = await client.get(
            url,
            params={
                "symbol": TWELVEDATA_SPOT_SYMBOL,
                "apikey": self._twelvedata_api_key,
            },
        )
        response.raise_for_status()
        payload: dict[str, Any] = response.json()
        return _parse_twelvedata_price(payload)

    async def _try_fetch_twelvedata_15m(self, client: httpx.AsyncClient) -> list[OHLCVBar]:
        """Fetch Twelve Data 15min bars; return empty only on HTTP 404 edge cases."""
        try:
            return await self._fetch_twelvedata_time_series(
                client, "15min", TWELVEDATA_15M_OUTPUTSIZE
            )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                logger.warning("Twelve Data 15min endpoint returned 404; omitting 15m sub-tier.")
                return []
            raise

    async def _fetch_twelvedata_gold_spot(
        self,
        client: httpx.AsyncClient,
    ) -> tuple[AssetSeries, list[OHLCVBar], list[OHLCVBar], list[OHLCVBar], list[OHLCVBar]]:
        """Fetch Twelve Data spot XAU/USD 15m, 1H, resampled 4H, 1D bars, and spot price."""
        bars_15m, bars_1h, bars_1d, spot_price = await asyncio.gather(
            self._try_fetch_twelvedata_15m(client),
            self._fetch_twelvedata_time_series(client, "1h", TWELVEDATA_1H_OUTPUTSIZE),
            self._fetch_twelvedata_time_series(client, "1day", TWELVEDATA_1D_OUTPUTSIZE),
            self._fetch_twelvedata_spot_price(client),
        )
        bars_4h = resample_1h_to_4h(bars_1h)
        if (
            len(bars_1h) < MIN_REQUIRED_BARS
            or len(bars_4h) < MIN_REQUIRED_BARS
            or len(bars_1d) < MIN_REQUIRED_BARS
        ):
            raise ValueError("Insufficient Twelve Data historical bars for EMA 52")

        xau_series = AssetSeries(
            logical_symbol="XAUUSD",
            ticker=TWELVEDATA_SPOT_SYMBOL,
            latest_price=spot_price,
            change_pct=_compute_change_pct(bars_1d, spot_price),
            bars=bars_1d,
            source_status="LIVE",
        )
        return xau_series, bars_15m, bars_1h, bars_4h, bars_1d

    async def _try_fetch_twelvedata_gold_spot(
        self,
        client: httpx.AsyncClient,
    ) -> tuple[AssetSeries, list[OHLCVBar], list[OHLCVBar], list[OHLCVBar], list[OHLCVBar]] | None:
        """Attempt Twelve Data spot XAU/USD fetch; warn and return None to trigger fallback."""
        try:
            return await self._fetch_twelvedata_gold_spot(client)
        except Exception as exc:
            logger.warning(
                "Twelve Data XAU/USD spot feed failed (%s: %s); falling back to Yahoo GC=F.",
                type(exc).__name__,
                exc,
            )
            return None

    async def _build_daily_series(
        self,
        client: httpx.AsyncClient,
        logical_symbol: str,
        ticker: str,
        fallback_anchor: Decimal | None,
    ) -> AssetSeries:
        """Fetch one daily asset series or return deterministic fallback series."""
        range_str = "2y" if logical_symbol == "XAUUSD" else "6mo"
        try:
            bars, latest_price = await self._fetch_chart(
                client=client,
                logical_symbol=logical_symbol,
                ticker=ticker,
                range_str=range_str,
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

    @staticmethod
    def _finalize_bundle(
        daily_assets: dict[str, AssetSeries],
        bars_15m: list[OHLCVBar],
        bars_1h: list[OHLCVBar],
        bars_4h: list[OHLCVBar],
        bars_1d: list[OHLCVBar],
    ) -> MarketFeedBundle:
        """Build final MarketFeedBundle from assembled daily assets and Gold bars."""
        any_fallback = any(series.source_status == "FALLBACK" for series in daily_assets.values())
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
            gold_15m_bars=bars_15m,
            gold_1h_bars=bars_1h,
            gold_4h_bars=bars_4h,
            gold_1d_bars=bars_1d,
        )

    async def _fetch_yahoo_gold_intraday(
        self,
        client: httpx.AsyncClient,
    ) -> tuple[
        tuple[list[OHLCVBar], Decimal] | BaseException,
        tuple[list[OHLCVBar], Decimal] | BaseException,
        tuple[list[OHLCVBar], Decimal] | BaseException,
    ]:
        """Fetch Yahoo GC=F 15m, 1mo/1h, and 3mo/1h series concurrently."""
        results = await asyncio.gather(
            self._fetch_chart(client, "XAUUSD", DAILY_TICKERS["XAUUSD"], "1mo", "15m"),
            self._fetch_chart(client, "XAUUSD", DAILY_TICKERS["XAUUSD"], "1mo", "1h"),
            self._fetch_chart(client, "XAUUSD", DAILY_TICKERS["XAUUSD"], "3mo", "1h"),
            return_exceptions=True,
        )
        return results[0], results[1], results[2]

    def _assemble_yahoo_gold_bundle(
        self,
        daily_assets: dict[str, AssetSeries],
        raw_15m: tuple[list[OHLCVBar], Decimal] | BaseException,
        raw_1h: tuple[list[OHLCVBar], Decimal] | BaseException,
        raw_3mo_1h: tuple[list[OHLCVBar], Decimal] | BaseException,
        fallback_anchor_gold: Decimal | None,
    ) -> MarketFeedBundle:
        """Validate Yahoo GC=F daily/intraday results and build bundle or fallback."""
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

        bars_15m: list[OHLCVBar] = (
            [] if isinstance(raw_15m, BaseException) else raw_15m[0][-TWELVEDATA_15M_OUTPUTSIZE:]
        )
        bars_1h_short, latest_1h_price = raw_1h
        bars_3mo_1h, _ = raw_3mo_1h
        bars_1h_long = bars_3mo_1h[-TWELVEDATA_1H_OUTPUTSIZE:]
        bars_1h = bars_1h_long if len(bars_1h_long) >= len(bars_1h_short) else bars_1h_short
        bars_4h = resample_1h_to_4h(bars_1h_long)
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

        if latest_1h_price > ZERO:
            daily_assets["XAUUSD"] = xau_daily.model_copy(
                update={
                    "latest_price": latest_1h_price,
                    "change_pct": _compute_change_pct(bars_1d, latest_1h_price),
                }
            )

        return self._finalize_bundle(
            daily_assets=daily_assets,
            bars_15m=bars_15m,
            bars_1h=bars_1h,
            bars_4h=bars_4h,
            bars_1d=bars_1d,
        )

    async def fetch_market_bundle(
        self,
        fallback_anchor_gold: Decimal | None = None,
    ) -> MarketFeedBundle:
        """Fetch cross-asset daily quotes and Gold 15m/1H/4H/1D bars with graceful fallback."""
        client, owns_client = self._acquire_client()
        try:
            if self._twelvedata_api_key is not None:
                non_gold_tasks = [
                    self._build_daily_series(client, sym, ticker, fallback_anchor_gold)
                    for sym, ticker in NON_GOLD_DAILY_TICKERS.items()
                ]
                non_gold_results, td_gold = await asyncio.gather(
                    asyncio.gather(*non_gold_tasks),
                    self._try_fetch_twelvedata_gold_spot(client),
                )
                daily_assets: dict[str, AssetSeries] = {
                    item.logical_symbol: item for item in non_gold_results
                }

                if td_gold is not None:
                    xau_series, bars_15m, bars_1h, bars_4h, bars_1d = td_gold
                    daily_assets["XAUUSD"] = xau_series
                    return self._finalize_bundle(
                        daily_assets=daily_assets,
                        bars_15m=bars_15m,
                        bars_1h=bars_1h,
                        bars_4h=bars_4h,
                        bars_1d=bars_1d,
                    )

                # Fallback to Yahoo GC=F while preserving already-fetched cross-assets.
                xau_daily_series, (raw_15m, raw_1h, raw_3mo_1h) = await asyncio.gather(
                    self._build_daily_series(
                        client, "XAUUSD", DAILY_TICKERS["XAUUSD"], fallback_anchor_gold
                    ),
                    self._fetch_yahoo_gold_intraday(client),
                )
                daily_assets["XAUUSD"] = xau_daily_series
                return self._assemble_yahoo_gold_bundle(
                    daily_assets=daily_assets,
                    raw_15m=raw_15m,
                    raw_1h=raw_1h,
                    raw_3mo_1h=raw_3mo_1h,
                    fallback_anchor_gold=fallback_anchor_gold,
                )

            daily_tasks = [
                self._build_daily_series(client, sym, ticker, fallback_anchor_gold)
                for sym, ticker in DAILY_TICKERS.items()
            ]
            daily_results, (raw_15m, raw_1h, raw_3mo_1h) = await asyncio.gather(
                asyncio.gather(*daily_tasks),
                self._fetch_yahoo_gold_intraday(client),
            )
            yahoo_daily_assets: dict[str, AssetSeries] = {
                item.logical_symbol: item for item in daily_results
            }
            return self._assemble_yahoo_gold_bundle(
                daily_assets=yahoo_daily_assets,
                raw_15m=raw_15m,
                raw_1h=raw_1h,
                raw_3mo_1h=raw_3mo_1h,
                fallback_anchor_gold=fallback_anchor_gold,
            )
        except Exception as exc:
            return build_fallback_bundle(
                reason=f"Market feed error ({type(exc).__name__}); using fallback snapshot",
                anchor_gold_price=fallback_anchor_gold,
            )
        finally:
            if owns_client:
                await client.aclose()

    async def _fetch_yahoo_latest(
        self,
        client: httpx.AsyncClient,
        logical_symbol: str,
        ticker: str,
    ) -> Decimal | None:
        """Fetch latest Yahoo chart price with graceful None on error."""
        try:
            _, latest_price = await self._fetch_chart(
                client=client,
                logical_symbol=logical_symbol,
                ticker=ticker,
                range_str="5d",
                interval_str="1d",
            )
            return latest_price
        except Exception:
            return None

    async def _fetch_gold_spot_only(
        self,
        client: httpx.AsyncClient,
        fallback_anchor_gold: Decimal | None,
    ) -> Decimal:
        """Fetch spot Gold quote via Twelve Data /price (1 credit) with GC=F fallback."""
        if self._twelvedata_api_key is not None:
            try:
                return await self._fetch_twelvedata_spot_price(client)
            except Exception as exc:
                logger.warning(
                    "Twelve Data /price poll failed (%s: %s); falling back to Yahoo GC=F.",
                    type(exc).__name__,
                    exc,
                )
        yahoo_gold = await self._fetch_yahoo_latest(client, "XAUUSD", DAILY_TICKERS["XAUUSD"])
        if yahoo_gold is not None:
            return yahoo_gold
        return fallback_anchor_gold or BASELINE_PRICES["XAUUSD"]

    async def fetch_spot_and_dxy(
        self,
        fallback_anchor_gold: Decimal | None = None,
    ) -> tuple[Decimal, Decimal | None]:
        """Lightweight 24/7 poll fetching only Gold spot (1 TD credit) and DXY."""
        client, owns_client = self._acquire_client()
        try:
            spot, dxy = await asyncio.gather(
                self._fetch_gold_spot_only(client, fallback_anchor_gold),
                self._fetch_yahoo_latest(client, "DXY", DAILY_TICKERS["DXY"]),
            )
            return spot, dxy
        finally:
            if owns_client:
                await client.aclose()
