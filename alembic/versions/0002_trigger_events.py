"""Add trigger_events table for 24/7 deterministic trigger watcher.

Revision ID: 0002_trigger_events
Revises: 0001_initial_workflow_schema
Create Date: 2026-12-12 16:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_trigger_events"
down_revision: str | None = "0001_initial_workflow_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NUMERIC_MONEY = sa.Numeric(18, 8)


def upgrade() -> None:
    op.create_table(
        "trigger_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("playbook_id", sa.Integer(), nullable=False),
        sa.Column("scenario_code", sa.String(length=16), nullable=False),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("trigger_price", NUMERIC_MONEY, nullable=False),
        sa.Column("invalidation_level", NUMERIC_MONEY, nullable=False),
        sa.Column("max_position_size", NUMERIC_MONEY, nullable=False),
        sa.Column("rule_matched", sa.String(length=255), nullable=False),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["playbook_id"], ["daily_playbooks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_trigger_events_playbook_id", "trigger_events", ["playbook_id"])


def downgrade() -> None:
    op.drop_index("ix_trigger_events_playbook_id", table_name="trigger_events")
    op.drop_table("trigger_events")
