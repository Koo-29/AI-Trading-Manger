"""Offline tests for Twelve Data spot XAU/USD adapter and GC=F fallback behavior."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from httpx import AsyncClient

from ai_trading_manager.core.config import get_settings
from ai_trading_manager.services.market_feed import MarketFeedClient


def _build_yahoo_payload(symbol: str, closes: list[float], step_hours: int = 24) -> dict[str, Any]:
    start = datetime(2026, 9, 1, tzinfo=UTC)
    timestamps = [
        int((start + timedelta(hours=step_hours * i)).timestamp()) for i in range(len(closes))
    ]
    return {
        "chart": {
            "result": [
                {
                    "meta": {"symbol": symbol, "regularMarketPrice": closes[-1]},
                    "timestamp": timestamps,
                    "indicators": {
                        "quote": [
                            {
                                "open": [c - 1.0 for c in closes],
                                "high": [c + 6.0 for c in closes],
                                "low": [c - 6.0 for c in closes],
                                "close": closes,
                                "volume": [1000 for _ in closes],
                            }
                        ]
                    },
                }
            ]
        }
    }


def _build_twelvedata_series(
    *,
    count: int,
    step_minutes: int,
    start_price: Decimal,
    step_delta: Decimal,
    weekdays_only: bool = False,
) -> dict[str, Any]:
    start = datetime(2025, 1, 6, 0, 0, tzinfo=UTC)
    values: list[dict[str, str]] = []
    cursor = start
    while len(values) < count:
        if not weekdays_only or cursor.weekday() < 5:
            idx = len(values)
            close_px = start_price + (step_delta * Decimal(idx))
            open_px = close_px - Decimal("0.8000")
            high_px = close_px + Decimal("4.5000")
            low_px = open_px - Decimal("3.5000")
            dt_fmt = "%Y-%m-%d" if step_minutes >= 1440 else "%Y-%m-%d %H:%M:%S"
            values.append(
                {
                    "datetime": cursor.strftime(dt_fmt),
                    "open": f"{open_px:.4f}",
                    "high": f"{high_px:.4f}",
                    "low": f"{low_px:.4f}",
                    "close": f"{close_px:.4f}",
                    "volume": "1500",
                }
            )
        cursor += timedelta(minutes=step_minutes)
    # Return reverse chronological like Twelve Data default to verify ascending normalization
    values.reverse()
    interval_label = "1day" if step_minutes >= 1440 else ("1h" if step_minutes == 60 else "15min")
    return {
        "meta": {"symbol": "XAU/USD", "interval": interval_label},
        "values": values,
        "status": "ok",
    }


def _yahoo_asset_response(request: httpx.Request) -> httpx.Response | None:
    path = request.url.path
    interval = request.url.params.get("interval", "1d")
    range_param = request.url.params.get("range", "6mo")
    if "GC%3DF" in path or "GC=F" in path:
        if interval == "1h" and range_param == "3mo":
            closes = [2700.0 + (i * 0.5) for i in range(240)]
            return httpx.Response(200, json=_build_yahoo_payload("GC=F", closes, 1))
        if interval == "1h":
            closes = [2750.0 + (i * 1.0) for i in range(72)]
            return httpx.Response(200, json=_build_yahoo_payload("GC=F", closes, 1))
        closes = [2680.0 + (i * 2.0) for i in range(68)]
        return httpx.Response(200, json=_build_yahoo_payload("GC=F", closes, 24))
    if "DX-Y.NYB" in path:
        closes = [100.0 + (i * 0.08) for i in range(68)]
        return httpx.Response(200, json=_build_yahoo_payload("DX-Y.NYB", closes, 24))
    if "%5EGSPC" in path or "^GSPC" in path:
        closes = [5900.0 + (i * 2.0) for i in range(68)]
        return httpx.Response(200, json=_build_yahoo_payload("^GSPC", closes, 24))
    if "BTC-USD" in path:
        closes = [92000.0 + (i * 80.0) for i in range(68)]
        return httpx.Response(200, json=_build_yahoo_payload("BTC-USD", closes, 24))
    if "CL%3DF" in path or "CL=F" in path:
        closes = [72.0 - (i * 0.03) for i in range(68)]
        return httpx.Response(200, json=_build_yahoo_payload("CL=F", closes, 24))
    if "%5ETYX" in path or "^TYX" in path:
        closes = [43.5 + (i * 0.02) for i in range(68)]
        return httpx.Response(200, json=_build_yahoo_payload("^TYX", closes, 24))
    return None


@pytest.mark.asyncio
async def test_twelvedata_primary_spot_xauusd_with_yahoo_cross_assets(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When TWELVEDATA_API_KEY is set, spot XAU/USD uses Twelve Data and skips Yahoo GC=F."""
    monkeypatch.setenv("TWELVEDATA_API_KEY", "td-test-key")
    get_settings.cache_clear()

    seen_hosts_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_hosts_paths.append(f"{request.url.host}{request.url.path}")
        if request.url.host == "api.twelvedata.com":
            assert request.url.params.get("apikey") == "td-test-key"
            assert request.url.params.get("symbol") == "XAU/USD"
            if request.url.path == "/price":
                return httpx.Response(200, json={"price": "3712.4500"})
            if request.url.path == "/time_series":
                interval = request.url.params.get("interval")
                if interval == "15min":
                    return httpx.Response(
                        200,
                        json=_build_twelvedata_series(
                            count=450,
                            step_minutes=15,
                            start_price=Decimal("3640.0000"),
                            step_delta=Decimal("0.1500"),
                        ),
                    )
                if interval == "1h":
                    return httpx.Response(
                        200,
                        json=_build_twelvedata_series(
                            count=720,
                            step_minutes=60,
                            start_price=Decimal("3500.0000"),
                            step_delta=Decimal("0.2800"),
                        ),
                    )
                if interval == "1day":
                    return httpx.Response(
                        200,
                        json=_build_twelvedata_series(
                            count=500,
                            step_minutes=1440,
                            start_price=Decimal("2950.0000"),
                            step_delta=Decimal("1.4500"),
                            weekdays_only=True,
                        ),
                    )
            return httpx.Response(404)

        yahoo_res = _yahoo_asset_response(request)
        return yahoo_res or httpx.Response(404)

    mock_transport = httpx.MockTransport(handler)
    feed = MarketFeedClient(transport=mock_transport)
    bundle = await feed.fetch_market_bundle()

    assert bundle.source_status == "LIVE"
    assert bundle.daily_assets["XAUUSD"].ticker == "XAU/USD"
    assert bundle.daily_assets["XAUUSD"].latest_price == Decimal("3712.4500")
    assert len(bundle.gold_15m_bars) == 450
    assert len(bundle.gold_1h_bars) == 720
    assert len(bundle.gold_4h_bars) == 180
    assert len(bundle.gold_1d_bars) == 500
    assert bundle.gold_1h_bars[0].timestamp < bundle.gold_1h_bars[-1].timestamp
    assert not any("GC=F" in item or "GC%3DF" in item for item in seen_hosts_paths)

    orig_init = MarketFeedClient.__init__

    def _patched_init(self: MarketFeedClient, **kwargs: Any) -> None:
        kwargs["transport"] = mock_transport
        orig_init(self, **kwargs)

    monkeypatch.setattr(MarketFeedClient, "__init__", _patched_init)
    refresh_res = await client.post("/api/v1/engine/refresh")
    assert refresh_res.status_code == 200
    refreshed = refresh_res.json()
    assert refreshed["source_status"] == "LIVE"
    assert refreshed["spot_price"] == "3712.4500"

    playbook_res = await client.get("/api/v1/playbooks/today")
    assert playbook_res.status_code == 200
    indicators_payload = playbook_res.json()["nodePayloads"]["engine/indicators"]
    assert len(indicators_payload["matrix"]) == 18
    assert len(indicators_payload["tiers"]) == 4
    assert "Macro Bias:" in indicators_payload["confluence_summary"]


@pytest.mark.asyncio
async def test_twelvedata_http_429_falls_back_to_yahoo_gcf(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """HTTP 429 from Twelve Data cleanly falls back to Yahoo GC=F without failing refresh."""
    monkeypatch.setenv("TWELVEDATA_API_KEY", "td-rate-limited")
    get_settings.cache_clear()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.twelvedata.com":
            return httpx.Response(429, json={"status": "error", "message": "rate limit"})
        return _yahoo_asset_response(request) or httpx.Response(404)

    mock_transport = httpx.MockTransport(handler)
    orig_init = MarketFeedClient.__init__

    def _patched_init(self: MarketFeedClient, **kwargs: Any) -> None:
        kwargs["transport"] = mock_transport
        orig_init(self, **kwargs)

    monkeypatch.setattr(MarketFeedClient, "__init__", _patched_init)

    refresh_res = await client.post("/api/v1/engine/refresh")
    assert refresh_res.status_code == 200
    refreshed = refresh_res.json()
    assert refreshed["source_status"] == "LIVE"
    assert refreshed["spot_price"] == "2821.0000"


@pytest.mark.asyncio
async def test_twelvedata_error_json_falls_back_to_yahoo_gcf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Twelve Data HTTP 200 error envelope falls back cleanly to Yahoo GC=F."""
    monkeypatch.setenv("TWELVEDATA_API_KEY", "td-quota-exhausted")
    get_settings.cache_clear()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.twelvedata.com":
            return httpx.Response(
                200,
                json={"code": 429, "message": "API credits exhausted", "status": "error"},
            )
        return _yahoo_asset_response(request) or httpx.Response(404)

    feed = MarketFeedClient(transport=httpx.MockTransport(handler))
    bundle = await feed.fetch_market_bundle()

    assert bundle.source_status == "LIVE"
    assert bundle.daily_assets["XAUUSD"].ticker == "GC=F"
    assert bundle.daily_assets["XAUUSD"].latest_price == Decimal("2821.0000")


@pytest.mark.asyncio
async def test_twelvedata_unset_uses_yahoo_gcf_unchanged() -> None:
    """When TWELVEDATA_API_KEY is unset, api.twelvedata.com is never called."""
    td_called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal td_called
        if request.url.host == "api.twelvedata.com":
            td_called = True
            return httpx.Response(500)
        return _yahoo_asset_response(request) or httpx.Response(404)

    feed = MarketFeedClient(transport=httpx.MockTransport(handler))
    bundle = await feed.fetch_market_bundle()

    assert td_called is False
    assert bundle.source_status == "LIVE"
    assert bundle.daily_assets["XAUUSD"].ticker == "GC=F"
    assert bundle.daily_assets["XAUUSD"].latest_price == Decimal("2821.0000")


@pytest.mark.asyncio
async def test_fetch_spot_and_dxy_uses_single_twelvedata_price_credit_and_falls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """24/7 poll fetches only /price (1 credit) from Twelve Data and falls back on HTTP 429."""
    monkeypatch.setenv("TWELVEDATA_API_KEY", "td-poll-key")
    get_settings.cache_clear()

    td_paths: list[str] = []

    def ok_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.twelvedata.com":
            td_paths.append(request.url.path)
            if request.url.path == "/price":
                return httpx.Response(200, json={"price": "3719.8050"})
            return httpx.Response(500)
        return _yahoo_asset_response(request) or httpx.Response(404)

    feed_ok = MarketFeedClient(transport=httpx.MockTransport(ok_handler))
    spot, dxy = await feed_ok.fetch_spot_and_dxy()

    assert td_paths == ["/price"]
    assert spot == Decimal("3719.8050")
    assert dxy is not None and dxy > Decimal("100")

    def rate_limit_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.twelvedata.com":
            return httpx.Response(429, json={"status": "error", "message": "limit reached"})
        return _yahoo_asset_response(request) or httpx.Response(404)

    feed_fallback = MarketFeedClient(transport=httpx.MockTransport(rate_limit_handler))
    fallback_spot, fallback_dxy = await feed_fallback.fetch_spot_and_dxy()

    assert fallback_spot == Decimal("2814.0000")
    assert fallback_dxy is not None and fallback_dxy > Decimal("100")
