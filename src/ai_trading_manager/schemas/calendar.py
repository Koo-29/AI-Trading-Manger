"""Pydantic v2 DTOs for deterministic Forex Factory USD economic calendar events."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

EconomicImpact = Literal["High", "Medium"]


class EconomicEvent(BaseModel):
    """Normalized USD macroeconomic release parsed from Forex Factory XML."""

    event_id: str
    title: str
    country: str = "USD"
    impact: EconomicImpact
    scheduled_at_utc: datetime
    scheduled_at_myt: datetime
    forecast: str = ""
    previous: str = ""
