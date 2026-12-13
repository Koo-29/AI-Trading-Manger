"""Async Telegram Bot notification formatter and dispatcher (Bot API via httpx)."""

import html
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Literal

import httpx

from ai_trading_manager.engine.risk_engine import (
    PRICE_QUANT,
    SIZE_QUANT,
    format_lots,
    format_oz_2,
)
from ai_trading_manager.schemas.calendar import EconomicEvent
from ai_trading_manager.schemas.trigger import TriggerMatch

TELEGRAM_API_BASE = "https://api.telegram.org"

_DIRECTION_MAP: dict[str, str] = {
    "LONG": "BUY (做多)",
    "SHORT": "SELL (做空)",
    "REDUCE": "CLOSE 50% / 减半仓位 (Hedge)",
    "FLAT": "CLOSE ALL / 全部平仓 (Stop Out)",
}


@dataclass(frozen=True, slots=True)
class TelegramDispatchResult:
    """Result of sending an HTML message via Telegram Bot API or dry-run mode."""

    dispatched: bool
    mode: Literal["telegram", "dry_run"]
    detail: str
    sent_at_utc: datetime


def _format_direction_mt5(direction: str) -> str:
    """Map engine direction enum string into actionable MT4/MT5 ticket action."""
    return _DIRECTION_MAP.get(direction.upper(), direction)


def _safe_decimal(raw: str) -> Decimal:
    """Parse exact Decimal string safely without float intermediate."""
    try:
        return Decimal(raw)
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _compute_tp1(entry: Decimal, tp2: Decimal) -> Decimal:
    """Compute midpoint TP1 target between entry and TP2 using Decimal math."""
    return ((entry + tp2) / Decimal("2")).quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)


def _esc(text: str) -> str:
    """Escape dynamic text cleanly for Telegram HTML parse mode."""
    return html.escape(text, quote=False)


def format_playbook_briefing_message(
    playbook_id: int,
    symbol: str,
    status: str,
    invalidation_level: str,
    max_position_size: str,
    spot_price: str | None = None,
    breakout_price: str | None = None,
    target_price: str | None = None,
    pullback_low: str | None = None,
    pullback_high: str | None = None,
    dxy_hedge_threshold: str = "105.2000",
    high_impact_events: Sequence[EconomicEvent] | None = None,
) -> str:
    """Format Today's Playbook summary as an HTML tap-to-copy MT5 execution ticket."""
    oz_dec = _safe_decimal(max_position_size)
    lots_str = format_lots(oz_dec)
    oz_2 = format_oz_2(oz_dec)

    half_oz = (oz_dec * Decimal("0.5")).quantize(SIZE_QUANT, rounding=ROUND_DOWN)
    half_lots = format_lots(half_oz)
    half_oz_2 = format_oz_2(half_oz)

    sl_safe = _esc(invalidation_level)
    dxy_safe = _esc(dxy_hedge_threshold)

    lines: list[str] = []
    if high_impact_events:
        lines.append("⚠️ <b>USD HIGH-IMPACT EVENT TODAY — 50% SIZE CAP ACTIVE</b>")
        for event in high_impact_events:
            myt_time = event.scheduled_at_myt.strftime("%H:%M MYT")
            fc = event.forecast or "N/A"
            prev = event.previous or "N/A"
            lines.append(
                f"• <code>{_esc(myt_time)}</code> · {_esc(event.title)} "
                f"(Forecast: <code>{_esc(fc)}</code>, Prev: <code>{_esc(prev)}</code>)"
            )
        lines.append("")

    lines.extend(
        [
            f"<b>AI Trading Manager · {_esc(symbol)} Playbook #{playbook_id}</b>",
            f"Status: <code>{_esc(status)}</code>",
        ]
    )
    if spot_price is not None:
        lines.append(f"Spot: <code>{_esc(spot_price)}</code>")

    lines.extend(
        [
            f"Volume (Max): <code>{lots_str}</code> Lots ({oz_2} oz)",
            f"Stop Loss (硬止损): <code>{sl_safe}</code>",
        ]
    )

    if breakout_price is not None and target_price is not None:
        bo_safe = _esc(breakout_price)
        tp2_safe = _esc(target_price)
        tp1_a = _compute_tp1(_safe_decimal(breakout_price), _safe_decimal(target_price))
        lines.extend(
            [
                "",
                "<b>[A] Breakout · BUY STOP (做多)</b>",
                f"Volume: <code>{lots_str}</code> Lots ({oz_2} oz)",
                f"Price: <code>{bo_safe}</code>",
                f"Stop Loss: <code>{sl_safe}</code>",
                f"TP1: <code>{tp1_a:.4f}</code>",
                f"TP2: <code>{tp2_safe}</code>",
            ]
        )

    if pullback_low is not None and pullback_high is not None:
        pb_low_safe = _esc(pullback_low)
        pb_high_safe = _esc(pullback_high)
        lines.extend(
            [
                "",
                "<b>[B] Pullback · BUY LIMIT (做多)</b>",
                f"Volume: <code>{lots_str}</code> Lots ({oz_2} oz)",
                f"Price: <code>{pb_high_safe}</code> "
                f"(Zone: <code>{pb_low_safe}</code> – <code>{pb_high_safe}</code>)",
                f"Stop Loss: <code>{sl_safe}</code>",
            ]
        )
        if breakout_price is not None and target_price is not None:
            lines.extend(
                [
                    f"TP1: <code>{_esc(breakout_price)}</code>",
                    f"TP2: <code>{_esc(target_price)}</code>",
                ]
            )

    lines.append(
        f"Hedge: DXY &gt; <code>{dxy_safe}</code> → CLOSE 50% / 减半仓位 "
        f"· Target Cap: <code>{half_lots}</code> Lots ({half_oz_2} oz)"
    )
    return "\n".join(lines)


def format_trigger_alert_message(symbol: str, match: TriggerMatch) -> str:
    """Format a real-time 24/7 Trigger Event MT5 ticket alert in Telegram HTML."""
    mt5_direction = _format_direction_mt5(match.direction)
    lots_str = format_lots(match.max_position_size)
    oz_2 = format_oz_2(match.max_position_size)
    size_label = "Target Cap" if match.direction in {"REDUCE", "FLAT"} else "Volume"

    if match.scenario_code == "PRE_EVENT_HEDGE":
        header = f"⏰ <b>Pre-Event Risk Alert · {_esc(symbol)}</b> (<code>PRE_EVENT_HEDGE</code>)"
    else:
        header = (
            f"🚨 <b>Trigger Alert · {_esc(symbol)}</b> "
            f"(<code>Scenario {_esc(match.scenario_code)}</code>)"
        )

    lines = [
        header,
        f"Action: <b>{_esc(mt5_direction)}</b>",
        f"{size_label}: <code>{lots_str}</code> Lots ({oz_2} oz)",
        f"Spot Price: <code>{match.trigger_price:.4f}</code>"
        if match.scenario_code == "PRE_EVENT_HEDGE"
        else f"Price: <code>{match.trigger_price:.4f}</code>",
        f"Stop Loss (硬止损): <code>{match.invalidation_level:.4f}</code>",
        f"Rule: {_esc(match.rule_matched)}",
    ]
    if match.scenario_code == "PRE_EVENT_HEDGE":
        lines.append("⚠️ Tighten Stop Loss or cut exposure 50% ahead of USD High-Impact release.")
    return "\n".join(lines)


class TelegramNotifier:
    """Async Telegram Bot API client with dry-run fallback when creds are unset."""

    def __init__(
        self,
        bot_token: str | None,
        chat_id: str | None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: float = 8.0,
    ) -> None:
        self._bot_token = bot_token
        self._chat_id = chat_id
        self._transport = transport
        self._timeout = timeout_seconds

    async def send_message(self, text: str) -> TelegramDispatchResult:
        """Send an HTML message to Telegram or validate in dry-run mode."""
        now_utc = datetime.now(UTC)
        if not self._bot_token or not self._chat_id:
            return TelegramDispatchResult(
                dispatched=True,
                mode="dry_run",
                detail=("TELEGRAM_BOT_TOKEN & TELEGRAM_CHAT_ID not configured — dry-run validated"),
                sent_at_utc=now_utc,
            )

        url = f"{TELEGRAM_API_BASE}/bot{self._bot_token}/sendMessage"
        payload = {
            "chat_id": self._chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                transport=self._transport,
            ) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                body = response.json()
                if isinstance(body, dict) and body.get("ok") is True:
                    return TelegramDispatchResult(
                        dispatched=True,
                        mode="telegram",
                        detail="Dispatched to Telegram Bot API",
                        sent_at_utc=now_utc,
                    )
                return TelegramDispatchResult(
                    dispatched=False,
                    mode="telegram",
                    detail="Telegram API returned ok=false",
                    sent_at_utc=now_utc,
                )
        except httpx.HTTPError as exc:
            return TelegramDispatchResult(
                dispatched=False,
                mode="telegram",
                detail=f"Telegram HTTP error ({type(exc).__name__})",
                sent_at_utc=now_utc,
            )
