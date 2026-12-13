"""Offline unit tests for TelegramNotifier and Markdown message formatters."""

import json
from decimal import Decimal

import httpx
import pytest

from ai_trading_manager.bot.notifier import (
    TelegramNotifier,
    format_playbook_briefing_message,
    format_trigger_alert_message,
)
from ai_trading_manager.schemas.trigger import TriggerMatch


@pytest.mark.asyncio
async def test_notifier_dry_run_when_credentials_missing() -> None:
    """Missing bot token or chat_id falls back cleanly to dry_run mode."""
    notifier = TelegramNotifier(bot_token=None, chat_id=None)
    result = await notifier.send_message("test message")
    assert result.dispatched is True
    assert result.mode == "dry_run"


@pytest.mark.asyncio
async def test_notifier_live_dispatch_with_mock_transport() -> None:
    """TelegramNotifier posts expected sendMessage payload with exact Decimal strings."""
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 101}})

    notifier = TelegramNotifier(
        bot_token="123456:TEST_TOKEN",
        chat_id="-100999888",
        transport=httpx.MockTransport(handler),
    )

    match = TriggerMatch(
        playbook_id=1,
        scenario_code="A",
        direction="LONG",
        trigger_price=Decimal("2748.0000"),
        invalidation_level=Decimal("2718.5000"),
        max_position_size=Decimal("41.0677"),
        rule_matched="XAUUSD (2748.0000) >= Breakout (2748.0000)",
    )
    text = format_trigger_alert_message("XAU/USD", match)
    briefing = format_playbook_briefing_message(
        playbook_id=1,
        symbol="XAU/USD",
        status="WATCHING",
        invalidation_level="2718.5000",
        max_position_size="41.0677",
        spot_price="2742.8500",
    )
    assert "2718.5000" in briefing
    assert "41.0677 oz" in briefing

    result = await notifier.send_message(text)
    assert result.dispatched is True
    assert result.mode == "telegram"
    assert captured["url"] == "https://api.telegram.org/bot123456:TEST_TOKEN/sendMessage"
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["chat_id"] == "-100999888"
    assert "2748.0000" in body["text"]
    assert "2718.5000" in body["text"]
    assert "41.0677 oz" in body["text"]


@pytest.mark.asyncio
async def test_notifier_handles_http_errors_and_timeouts_gracefully() -> None:
    """Telegram 401 or ConnectTimeout returns dispatched=False without raising."""

    def unauthorized_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"ok": False, "description": "Unauthorized"})

    notifier_401 = TelegramNotifier(
        bot_token="bad",
        chat_id="123",
        transport=httpx.MockTransport(unauthorized_handler),
    )
    res_401 = await notifier_401.send_message("hello")
    assert res_401.dispatched is False
    assert res_401.mode == "telegram"

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("simulated timeout", request=request)

    notifier_timeout = TelegramNotifier(
        bot_token="bad",
        chat_id="123",
        transport=httpx.MockTransport(timeout_handler),
    )
    res_timeout = await notifier_timeout.send_message("hello")
    assert res_timeout.dispatched is False
    assert "ConnectTimeout" in res_timeout.detail
