"""Offline unit tests for TelegramNotifier and HTML tap-to-copy MT5 formatters."""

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
        max_position_size="32.2355",
        spot_price="2742.8500",
        breakout_price="2748.0000",
        target_price="2775.0000",
        pullback_low="2728.4000",
        pullback_high="2732.0000",
        dxy_hedge_threshold="105.2000",
    )
    assert "Stop Loss (硬止损): `2718.5000`" not in briefing
    assert "Stop Loss (硬止损): <code>2718.5000</code>" in briefing
    assert "Volume (Max): <code>0.32</code> Lots (32.24 oz)" in briefing
    assert "<b>[A] Breakout · BUY STOP (做多)</b>" in briefing
    assert "Volume: <code>0.32</code> Lots (32.24 oz)" in briefing
    assert "Price: <code>2748.0000</code>" in briefing
    assert "Stop Loss: <code>2718.5000</code>" in briefing
    assert "TP1: <code>2761.5000</code>" in briefing
    assert "TP2: <code>2775.0000</code>" in briefing
    assert "<b>[B] Pullback · BUY LIMIT (做多)</b>" in briefing
    assert (
        "Price: <code>2732.0000</code> (Zone: <code>2728.4000</code> – <code>2732.0000</code>)"
    ) in briefing
    assert "TP1: <code>2748.0000</code>" in briefing
    assert "Target Cap: <code>0.16</code> Lots (16.12 oz)" in briefing

    # Verify iOS MT5 order inside Scenario A: Volume -> Price -> Stop Loss -> TP1 -> TP2
    a_start = briefing.index("<b>[A] Breakout · BUY STOP (做多)</b>")
    b_start = briefing.index("<b>[B] Pullback · BUY LIMIT (做多)</b>")
    a_block = briefing[a_start:b_start]
    assert (
        a_block.index("Volume:")
        < a_block.index("Price:")
        < a_block.index("Stop Loss:")
        < a_block.index("TP1:")
        < a_block.index("TP2:")
    )

    result = await notifier.send_message(text)
    assert result.dispatched is True
    assert result.mode == "telegram"
    assert captured["url"] == "https://api.telegram.org/bot123456:TEST_TOKEN/sendMessage"
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["chat_id"] == "-100999888"
    assert body["parse_mode"] == "HTML"
    assert "Action: <b>BUY (做多)</b>" in body["text"]
    assert "Volume: <code>0.41</code> Lots (41.07 oz)" in body["text"]
    assert "Price: <code>2748.0000</code>" in body["text"]
    assert "Stop Loss (硬止损): <code>2718.5000</code>" in body["text"]
    assert (
        body["text"].index("Volume:")
        < body["text"].index("Price:")
        < body["text"].index("Stop Loss")
    )


def test_trigger_alert_mt5_directions_for_short_reduce_and_flat() -> None:
    """SELL, CLOSE 50%, and CLOSE ALL directions map cleanly with Lot/oz caps."""
    short_match = TriggerMatch(
        playbook_id=2,
        scenario_code="C",
        direction="SHORT",
        trigger_price=Decimal("2715.0000"),
        invalidation_level=Decimal("2735.0000"),
        max_position_size=Decimal("50.0000"),
        rule_matched="Bearish break",
    )
    short_msg = format_trigger_alert_message("XAU/USD", short_match)
    assert "Action: <b>SELL (做空)</b>" in short_msg
    assert "Volume: <code>0.50</code> Lots (50.00 oz)" in short_msg

    hedge_match = TriggerMatch(
        playbook_id=2,
        scenario_code="HEDGE",
        direction="REDUCE",
        trigger_price=Decimal("2742.8500"),
        invalidation_level=Decimal("2718.5000"),
        max_position_size=Decimal("16.1177"),
        rule_matched="DXY > 105.2000 & Rising",
    )
    hedge_msg = format_trigger_alert_message("XAU/USD", hedge_match)
    assert "Action: <b>CLOSE 50% / 减半仓位 (Hedge)</b>" in hedge_msg
    assert "Target Cap: <code>0.16</code> Lots (16.12 oz)" in hedge_msg
    assert "DXY &gt; 105.2000 &amp; Rising" in hedge_msg

    flat_match = TriggerMatch(
        playbook_id=2,
        scenario_code="INVALIDATION",
        direction="FLAT",
        trigger_price=Decimal("2718.0000"),
        invalidation_level=Decimal("2718.5000"),
        max_position_size=Decimal("0.0000"),
        rule_matched="Hard stop hit < 2718.5000",
    )
    flat_msg = format_trigger_alert_message("XAU/USD", flat_match)
    assert "Action: <b>CLOSE ALL / 全部平仓 (Stop Out)</b>" in flat_msg
    assert "Target Cap: <code>0.00</code> Lots (0.00 oz)" in flat_msg
    assert "Stop Loss (硬止损): <code>2718.5000</code>" in flat_msg
    assert "Hard stop hit &lt; 2718.5000" in flat_msg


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
