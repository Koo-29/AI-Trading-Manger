"""Async Telegram Bot notification formatter and dispatcher (Bot API via httpx)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

import httpx

from ai_trading_manager.schemas.trigger import TriggerMatch

TELEGRAM_API_BASE = "https://api.telegram.org"


@dataclass(frozen=True, slots=True)
class TelegramDispatchResult:
    """Result of sending a Markdown message via Telegram Bot API or dry-run mode."""

    dispatched: bool
    mode: Literal["telegram", "dry_run"]
    detail: str
    sent_at_utc: datetime


def format_playbook_briefing_message(
    playbook_id: int,
    symbol: str,
    status: str,
    invalidation_level: str,
    max_position_size: str,
    spot_price: str | None = None,
) -> str:
    """Format Today's Playbook summary as structured Telegram Markdown."""
    lines = [
        f"*AI Trading Manager · {symbol} Playbook #{playbook_id}*",
        f"Status: `{status}`",
    ]
    if spot_price is not None:
        lines.append(f"Spot: `{spot_price}`")
    lines.extend(
        [
            f"Hard Invalidation: `{invalidation_level}`",
            f"Max Position Size: `{max_position_size} oz`",
        ]
    )
    return "\n".join(lines)


def format_trigger_alert_message(symbol: str, match: TriggerMatch) -> str:
    """Format a real-time 24/7 Trigger Event trade recommendation in Markdown."""
    return "\n".join(
        [
            f"🚨 *Trigger Alert · {symbol}* (`Scenario {match.scenario_code}`)",
            f"Direction: *{match.direction}*",
            f"Trigger Price: `{match.trigger_price:.4f}`",
            f"Hard Invalidation: `{match.invalidation_level:.4f}`",
            f"Max Position Cap: `{match.max_position_size:.4f} oz`",
            f"Rule: `{match.rule_matched}`",
        ]
    )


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
        """Send a Markdown message to Telegram or validate in dry-run mode."""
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
            "parse_mode": "Markdown",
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
