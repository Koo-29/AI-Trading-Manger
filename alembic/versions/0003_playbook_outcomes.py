"""Add automated outcome grading columns to daily_playbooks.

Revision ID: 0003_playbook_outcomes
Revises: 0002_trigger_events
Create Date: 2026-12-13 14:20:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_playbook_outcomes"
down_revision: str | None = "0002_trigger_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NUMERIC_MONEY = sa.Numeric(18, 8)


def upgrade() -> None:
    with op.batch_alter_table("daily_playbooks") as batch_op:
        batch_op.add_column(sa.Column("outcome", sa.String(length=16), nullable=True))
        batch_op.add_column(sa.Column("realized_r", NUMERIC_MONEY, nullable=True))
        batch_op.add_column(sa.Column("graded_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index("ix_daily_playbooks_outcome", ["outcome"])


def downgrade() -> None:
    with op.batch_alter_table("daily_playbooks") as batch_op:
        batch_op.drop_index("ix_daily_playbooks_outcome")
        batch_op.drop_column("graded_at")
        batch_op.drop_column("realized_r")
        batch_op.drop_column("outcome")
