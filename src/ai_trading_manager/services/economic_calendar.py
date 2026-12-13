"""Deterministic Forex Factory USD economic calendar adapter with 6h TTL cache."""

from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from typing import Literal

import httpx

from ai_trading_manager.core.config import Settings, get_settings
from ai_trading_manager.schemas.calendar import EconomicEvent, EconomicImpact

logger = logging.getLogger(__name__)

MYT_TZ = timezone(timedelta(hours=8))
DEFAULT_TIMEOUT_SECONDS = 8.0

_SHARED_CACHE_EVENTS: list[EconomicEvent] = []
_SHARED_CACHE_FETCHED_AT_UTC: datetime | None = None
_SHARED_CACHE_URL: str | None = None


def clear_economic_calendar_cache() -> None:
    """Reset the shared module-level 6h Forex Factory XML cache (used in tests)."""
    global _SHARED_CACHE_EVENTS, _SHARED_CACHE_FETCHED_AT_UTC, _SHARED_CACHE_URL
    _SHARED_CACHE_EVENTS = []
    _SHARED_CACHE_FETCHED_AT_UTC = None
    _SHARED_CACHE_URL = None


def _parse_ff_date_and_time(raw_date: str, raw_time: str) -> datetime | None:
    """Parse Forex Factory UTC <date> + <time> strings into an aware UTC datetime."""
    date_text = raw_date.strip()
    time_text = raw_time.strip().lower()
    if not date_text or not time_text:
        return None
    if time_text in {"all day", "tentative", "n/a", "-"}:
        return None

    parsed_date: date | None = None
    for fmt in ("%m-%d-%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            parsed_date = datetime.strptime(date_text, fmt).date()
            break
        except ValueError:
            continue
    if parsed_date is None:
        return None

    hour: int
    minute: int
    match_12h = re.fullmatch(r"(\d{1,2}):(\d{2})\s*(am|pm)", time_text)
    match_24h = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", time_text)
    if match_12h is not None:
        hour = int(match_12h.group(1))
        minute = int(match_12h.group(2))
        ampm = match_12h.group(3)
        if ampm == "pm" and hour != 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
    elif match_24h is not None:
        hour = int(match_24h.group(1))
        minute = int(match_24h.group(2))
    else:
        return None

    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None

    return datetime(
        parsed_date.year,
        parsed_date.month,
        parsed_date.day,
        hour,
        minute,
        tzinfo=UTC,
    )


def _make_event_id(title: str, scheduled_at_utc: datetime) -> str:
    """Build a stable deterministic identifier for a calendar release."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "usd-event"
    return f"{scheduled_at_utc.strftime('%Y%m%dT%H%MZ')}-{slug[:48]}"


def parse_forex_factory_xml(
    xml_text: str,
    market_tz: tzinfo = MYT_TZ,
) -> list[EconomicEvent]:
    """Parse Forex Factory weekly XML into USD High/Medium EconomicEvent models."""
    if not xml_text.strip():
        return []
    root = ET.fromstring(xml_text)

    events: list[EconomicEvent] = []
    for node in root.findall("event"):
        country = (node.findtext("country") or "").strip().upper()
        if country != "USD":
            continue

        impact_raw = (node.findtext("impact") or "").strip().title()
        if impact_raw not in {"High", "Medium"}:
            continue
        impact: EconomicImpact = "High" if impact_raw == "High" else "Medium"

        title = (node.findtext("title") or "").strip()
        if not title:
            continue

        dt_utc = _parse_ff_date_and_time(
            raw_date=node.findtext("date") or "",
            raw_time=node.findtext("time") or "",
        )
        if dt_utc is None:
            continue

        forecast = (node.findtext("forecast") or "").strip()
        previous = (node.findtext("previous") or "").strip()
        dt_myt = dt_utc.astimezone(market_tz)

        events.append(
            EconomicEvent(
                event_id=_make_event_id(title, dt_utc),
                title=title,
                country="USD",
                impact=impact,
                scheduled_at_utc=dt_utc,
                scheduled_at_myt=dt_myt,
                forecast=forecast,
                previous=previous,
            )
        )

    events.sort(key=lambda item: item.scheduled_at_utc)
    return events


def filter_events_for_date(
    events: Sequence[EconomicEvent],
    target_date_myt: date,
    *,
    high_impact_only: bool = False,
) -> list[EconomicEvent]:
    """Return calendar events falling on target_date_myt in Asia/Kuala_Lumpur (UTC+8)."""
    filtered: list[EconomicEvent] = []
    for event in events:
        event_date_myt = event.scheduled_at_utc.astimezone(MYT_TZ).date()
        if event_date_myt != target_date_myt:
            continue
        if high_impact_only and event.impact != "High":
            continue
        filtered.append(event)
    return filtered


def format_events_for_prompt(events: Sequence[EconomicEvent]) -> str:
    """Format USD EconomicEvent list into a concise prompt block for LLM analysts."""
    if not events:
        return "None scheduled today."
    lines: list[str] = []
    for event in events:
        time_myt = event.scheduled_at_utc.astimezone(MYT_TZ).strftime("%H:%M MYT")
        fc_part = f"Forecast {event.forecast}" if event.forecast else "Forecast N/A"
        prev_part = f"Prev {event.previous}" if event.previous else "Prev N/A"
        lines.append(
            f"- [{event.impact.upper()}] {time_myt} | {event.title} ({fc_part}, {prev_part})"
        )
    return "\n".join(lines)


class EconomicCalendarClient:
    """Async Forex Factory USD calendar fetcher with 6h TTL cache and graceful fallback."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        ttl_seconds: int | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._transport = transport
        self._timeout = timeout_seconds
        self._ttl_seconds = (
            ttl_seconds if ttl_seconds is not None else self._settings.economic_calendar_ttl_seconds
        )
        self._local_cache_events: list[EconomicEvent] = []
        self._local_cache_fetched_at_utc: datetime | None = None

    def _get_cache_entry(self) -> tuple[list[EconomicEvent], datetime | None]:
        if self._transport is not None:
            return self._local_cache_events, self._local_cache_fetched_at_utc
        if self._settings.economic_calendar_url == _SHARED_CACHE_URL:
            return _SHARED_CACHE_EVENTS, _SHARED_CACHE_FETCHED_AT_UTC
        return [], None

    def _set_cache_entry(self, events: list[EconomicEvent], fetched_at_utc: datetime) -> None:
        if self._transport is not None:
            self._local_cache_events = events
            self._local_cache_fetched_at_utc = fetched_at_utc
            return
        global _SHARED_CACHE_EVENTS, _SHARED_CACHE_FETCHED_AT_UTC, _SHARED_CACHE_URL
        _SHARED_CACHE_EVENTS = events
        _SHARED_CACHE_FETCHED_AT_UTC = fetched_at_utc
        _SHARED_CACHE_URL = self._settings.economic_calendar_url

    async def fetch_weekly_usd_events(
        self,
        now_utc: datetime | None = None,
        *,
        force_refresh: bool = False,
    ) -> list[EconomicEvent]:
        """Fetch USD High/Medium events from Forex Factory XML with 6h TTL caching."""
        if not self._settings.economic_calendar_enabled:
            return []

        now = (now_utc or datetime.now(UTC)).astimezone(UTC)
        cached_events, cached_at = self._get_cache_entry()
        if (
            not force_refresh
            and cached_at is not None
            and (now - cached_at).total_seconds() < self._ttl_seconds
        ):
            return list(cached_events)

        try:
            headers = {"User-Agent": "Mozilla/5.0 (compatible; AITradingManager/0.2)"}
            async with httpx.AsyncClient(
                timeout=self._timeout,
                transport=self._transport,
                headers=headers,
            ) as client:
                response = await client.get(self._settings.economic_calendar_url)
                response.raise_for_status()
                events = parse_forex_factory_xml(response.text)
            self._set_cache_entry(events, now)
            return list(events)
        except (httpx.HTTPError, ET.ParseError, ValueError) as exc:
            logger.warning(
                "Forex Factory USD calendar fetch failed (%s: %s); returning fallback cache.",
                type(exc).__name__,
                exc,
            )
            return list(cached_events)

    async def fetch_today_usd_events(
        self,
        now_utc: datetime | None = None,
        *,
        high_impact_only: bool = False,
    ) -> list[EconomicEvent]:
        """Fetch today's USD High/Medium calendar releases in Asia/Kuala_Lumpur (UTC+8)."""
        now = (now_utc or datetime.now(UTC)).astimezone(UTC)
        today_myt = now.astimezone(MYT_TZ).date()
        events = await self.fetch_weekly_usd_events(now_utc=now)
        return filter_events_for_date(
            events,
            target_date_myt=today_myt,
            high_impact_only=high_impact_only,
        )


def resolve_calendar_client_mode(client: EconomicCalendarClient) -> Literal["enabled", "disabled"]:
    """Return whether economic calendar guardrails are active for status reporting."""
    return "enabled" if client._settings.economic_calendar_enabled else "disabled"
