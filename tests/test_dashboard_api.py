"""Integration tests for /health and /api/v1/* dashboard endpoints."""

import pytest
from httpx import AsyncClient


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
    assert playbook["nodePayloads"]["engine/risk"]["invalidation_level"] == "2718.5000"
    assert playbook["nodePayloads"]["engine/risk"]["max_position_size"] == "41.0677"
    assert len(playbook["scenarios"]) == 4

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
