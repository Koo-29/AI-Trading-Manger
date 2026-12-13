"""Domain enums for Playbook state machine and multi-agent workflow."""

from enum import StrEnum


class PlaybookStatus(StrEnum):
    """Lifecycle states of a daily gold trading playbook."""

    DRAFT = "DRAFT"
    RED_TEAM_REVIEW = "RED_TEAM_REVIEW"
    REJECTED = "REJECTED"
    RISK_APPROVED = "RISK_APPROVED"
    WATCHING = "WATCHING"
    TRIGGERED = "TRIGGERED"
    REVIEWED = "REVIEWED"
    FAILED = "FAILED"


class AgentType(StrEnum):
    """Analyst & reasoning node categories contributing to a daily playbook."""

    NEWS = "NEWS"
    MACRO = "MACRO"
    CHART = "CHART"
    SENTIMENT = "SENTIMENT"
    STRATEGIST = "STRATEGIST"
    RED_TEAM = "RED_TEAM"
    REVIEWER = "REVIEWER"


class RedTeamVerdict(StrEnum):
    """Adversarial Red Team audit decision."""

    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class PlaybookOutcome(StrEnum):
    """Graded execution outcome of a daily trading playbook."""

    WIN = "WIN"
    LOSS = "LOSS"
    OPEN = "OPEN"
    EXPIRED = "EXPIRED"
    NO_TRADE = "NO_TRADE"
