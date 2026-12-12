"""Pydantic v2 DTOs for the 24-hour background scheduler status endpoint."""

from datetime import datetime

from pydantic import BaseModel


class SchedulerStatusResponse(BaseModel):
    """Response schema for GET /api/v1/scheduler/status."""

    enabled: bool
    running: bool
    timezone: str
    poll_interval_seconds: int
    watcher_active: bool
    next_review_run_utc: datetime
    next_premarket_run_utc: datetime
    next_briefing_run_utc: datetime
    next_run_label: str
    last_review_at_utc: datetime | None = None
    last_premarket_at_utc: datetime | None = None
    last_briefing_at_utc: datetime | None = None
    last_trigger_poll_at_utc: datetime | None = None
    last_poll_display: str
    last_error: str | None = None
