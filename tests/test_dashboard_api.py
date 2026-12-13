"""Integration tests for /health and /api/v1/* dashboard endpoints."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from httpx import AsyncClient

from ai_trading_manager.services.market_feed import MarketFeedClient


def _build_yahoo_chart_payload(
    symbol: str,
    closes: list[float],
    step_hours: int = 24,
) -> dict[str, Any]:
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


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient) -> None:
    """GET /health confirms API and async SQLite database connectivity."""
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


@pytest.mark.asyncio
async def test_engine_metrics_endpoint_returns_exact_decimal_strings(client: AsyncClient) -> None:
    """GET /api/v1/engine/metrics exposes deterministic Decimal risk strings."""
    response = await client.get("/api/v1/engine/metrics")
    assert response.status_code == 200
    data = response.json()

    assert data["symbol"] == "XAU/USD"
    assert data["spotPrice"] == "2742.8500"
    assert data["riskBudgetPct"] == "1.00"
    assert data["riskBudgetUsd"] == "1,000.00"
    assert data["atr14"] == "18.4500"
    assert data["hardInvalidationLevel"] == "2718.5000"
    assert data["maxPositionSizeOz"] == "41.0677"
    assert data["maxPositionSizeLots"] == "0.41"
    assert data["anomalyAlert"]["detected"] is True
    assert len(data["chartSignals"]) == 3


@pytest.mark.asyncio
async def test_playbook_today_and_lessons_endpoints(client: AsyncClient) -> None:
    """GET /api/v1/playbooks/today and /api/v1/lessons serve persisted workflow state."""
    playbook_res = await client.get("/api/v1/playbooks/today")
    assert playbook_res.status_code == 200
    playbook = playbook_res.json()

    assert playbook["symbol"] == "XAU/USD"
    assert playbook["status"] == "WATCHING"
    assert playbook["revisionRound"] == 2
    assert playbook["redTeamVerdict"] == "APPROVED"
    assert playbook["maxPositionSizeOz"] == "41.0677"
    assert playbook["maxPositionSizeLots"] == "0.41"
    assert playbook["nodePayloads"]["engine/risk"]["invalidation_level"] == "2718.5000"
    assert playbook["nodePayloads"]["engine/risk"]["max_position_size"] == "41.0677"
    assert playbook["nodePayloads"]["engine/risk"]["max_position_size_lots"] == "0.41"
    assert len(playbook["scenarios"]) == 4
    for sc in playbook["scenarios"]:
        assert "4H 4H" not in sc["condition"]
    assert playbook["priceLadder"] == {
        "stopLoss": "2718.5000",
        "pullbackLow": "2728.4000",
        "pullbackHigh": "2732.0000",
        "spot": "2742.8500",
        "breakout": "2748.0000",
        "tp1": "2761.5000",
        "tp2": "2775.0000",
    }

    lessons_res = await client.get("/api/v1/lessons")
    assert lessons_res.status_code == 200
    lessons = lessons_res.json()
    assert len(lessons) >= 1
    assert lessons[0]["category"] == "MACRO"


@pytest.mark.asyncio
async def test_bot_notify_endpoint(client: AsyncClient) -> None:
    """POST /api/v1/bot/notify validates payload and returns structured dispatch result."""
    response = await client.post(
        "/api/v1/bot/notify",
        json={
            "playbook_id": 1,
            "symbol": "XAU/USD",
            "status": "WATCHING",
            "invalidation_level": "2718.5000",
            "max_position_size": "41.0677",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["dispatched"] is True
    assert body["mode"] in {"dry_run", "telegram"}
    assert "XAU/USD" in body["message"]


@pytest.mark.asyncio
async def test_engine_refresh_with_mocked_yahoo_feed(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/v1/engine/refresh computes live indicators/correlations and updates API state."""

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        interval = request.url.params.get("interval", "1d")
        range_param = request.url.params.get("range", "6mo")

        if "GC%3DF" in path or "GC=F" in path:
            if interval == "1h" and range_param == "3mo":
                closes = [2700.0 + (i * 0.6) for i in range(240)]
                return httpx.Response(200, json=_build_yahoo_chart_payload("GC=F", closes, 1))
            if interval == "1h":
                closes = [2760.0 + (i * 1.25) for i in range(72)]
                return httpx.Response(200, json=_build_yahoo_chart_payload("GC=F", closes, 1))
            closes = [2680.0 + (i * 2.5) for i in range(68)]
            return httpx.Response(200, json=_build_yahoo_chart_payload("GC=F", closes, 24))
        if "DX-Y.NYB" in path:
            closes = [100.0 + (i * 0.08) for i in range(68)]
            return httpx.Response(200, json=_build_yahoo_chart_payload("DX-Y.NYB", closes, 24))
        if "%5EGSPC" in path or "^GSPC" in path:
            closes = [5900.0 + (i * 2.0) for i in range(68)]
            return httpx.Response(200, json=_build_yahoo_chart_payload("^GSPC", closes, 24))
        if "BTC-USD" in path:
            closes = [92000.0 + (i * 80.0) for i in range(68)]
            return httpx.Response(200, json=_build_yahoo_chart_payload("BTC-USD", closes, 24))
        if "CL%3DF" in path or "CL=F" in path:
            closes = [72.0 - (i * 0.03) for i in range(68)]
            return httpx.Response(200, json=_build_yahoo_chart_payload("CL=F", closes, 24))
        if "%5ETYX" in path or "^TYX" in path:
            closes = [43.5 + (i * 0.02) for i in range(68)]
            return httpx.Response(200, json=_build_yahoo_chart_payload("^TYX", closes, 24))
        return httpx.Response(404)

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
    assert refreshed["spot_price"] == "2848.7500"
    assert refreshed["anomaly_detected"] is True
    assert Decimal(refreshed["atr_14"]) > Decimal("0")
    assert Decimal(refreshed["max_position_size_oz"]) > Decimal("0")

    metrics_res = await client.get("/api/v1/engine/metrics")
    assert metrics_res.status_code == 200
    metrics = metrics_res.json()
    assert metrics["spotPrice"] == "2848.7500"
    assert metrics["hardInvalidationLevel"] == refreshed["invalidation_level"]
    assert metrics["maxPositionSizeOz"] == refreshed["max_position_size_oz"]

    playbook_res = await client.get("/api/v1/playbooks/today")
    assert playbook_res.status_code == 200
    playbook = playbook_res.json()
    assert playbook["nodePayloads"]["engine/correlations"]["source_status"] == "LIVE"
    assert "4H" in playbook["nodePayloads"]["engine/indicators"]["timeframes"]
    assert playbook["macroMetrics"]["ust30yYield"].endswith("%")


@pytest.mark.asyncio
async def test_engine_refresh_graceful_fallback_on_timeout(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Upstream timeouts fall back cleanly to valid Decimal snapshot with HTTP 200."""

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("simulated timeout", request=request)

    mock_transport = httpx.MockTransport(timeout_handler)
    orig_init = MarketFeedClient.__init__

    def _patched_init(self: MarketFeedClient, **kwargs: Any) -> None:
        kwargs["transport"] = mock_transport
        orig_init(self, **kwargs)

    monkeypatch.setattr(MarketFeedClient, "__init__", _patched_init)

    refresh_res = await client.post("/api/v1/engine/refresh")
    assert refresh_res.status_code == 200
    body = refresh_res.json()
    assert body["source_status"] == "FALLBACK"
    assert body["fallback_reason"] is not None
    assert Decimal(body["spot_price"]) > Decimal("0")
    assert Decimal(body["max_position_size_oz"]) > Decimal("0")


@pytest.mark.asyncio
async def test_trigger_evaluate_silent_then_breakout_and_cooldown(client: AsyncClient) -> None:
    """Silent tick is no-op; breakout transitions to TRIGGERED and suppresses repeats."""
    silent_res = await client.post(
        "/api/v1/triggers/evaluate",
        json={"current_price": "2740.0000", "dxy_price": "104.5000"},
    )
    assert silent_res.status_code == 200
    silent_body = silent_res.json()
    assert silent_body["silent"] is True
    assert silent_body["triggered_count"] == 0
    assert silent_body["telegram_dispatched"] is False
    assert silent_body["telegram_mode"] == "silent"

    empty_list = await client.get("/api/v1/playbooks/1/triggers")
    assert empty_list.status_code == 200
    assert empty_list.json() == []

    breakout_res = await client.post(
        "/api/v1/triggers/evaluate",
        json={"current_price": "2750.0000", "dxy_price": "104.5000"},
    )
    assert breakout_res.status_code == 200
    breakout_body = breakout_res.json()
    assert breakout_body["silent"] is False
    assert breakout_body["triggered_count"] == 1
    assert breakout_body["playbook_status"] == "TRIGGERED"
    assert breakout_body["telegram_dispatched"] is True
    assert breakout_body["events"][0]["scenario_code"] == "A"
    assert breakout_body["events"][0]["trigger_price"] == "2750.0000"
    assert breakout_body["events"][0]["max_position_size"] == "41.0677"
    assert breakout_body["events"][0]["max_position_size_lots"] == "0.41"

    persisted_list = await client.get("/api/v1/playbooks/1/triggers")
    assert persisted_list.status_code == 200
    assert len(persisted_list.json()) == 1

    repeat_res = await client.post(
        "/api/v1/triggers/evaluate",
        json={"current_price": "2751.0000", "dxy_price": "104.5000"},
    )
    assert repeat_res.status_code == 200
    repeat_body = repeat_res.json()
    assert repeat_body["silent"] is True
    assert repeat_body["triggered_count"] == 0
    assert repeat_body["suppressed_codes"] == ["A"]
