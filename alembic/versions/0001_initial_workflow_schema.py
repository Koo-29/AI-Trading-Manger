"""Initial multi-agent playbook and lessons learned workflow schema.

Revision ID: 0001_initial_workflow_schema
Revises:
Create Date: 2026-12-12 08:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_workflow_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NUMERIC_MONEY = sa.Numeric(18, 8)


def upgrade() -> None:
    op.create_table(
        "daily_playbooks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("trading_date", sa.Date(), nullable=False),
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("revision_round", sa.Integer(), nullable=False),
        sa.Column("thesis_summary", sa.Text(), nullable=False),
        sa.Column("scenarios_json", sa.JSON(), nullable=False),
        sa.Column("spot_price", NUMERIC_MONEY, nullable=False),
        sa.Column("breakout_price", NUMERIC_MONEY, nullable=False),
        sa.Column("target_price", NUMERIC_MONEY, nullable=False),
        sa.Column("invalidation_level", NUMERIC_MONEY, nullable=True),
        sa.Column("max_position_size", NUMERIC_MONEY, nullable=True),
        sa.Column("atr_value", NUMERIC_MONEY, nullable=True),
        sa.Column("briefing_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("trading_date", "symbol", name="uq_daily_playbooks_date_symbol"),
    )
    op.create_index("ix_daily_playbooks_trading_date", "daily_playbooks", ["trading_date"])
    op.create_index("ix_daily_playbooks_symbol", "daily_playbooks", ["symbol"])
    op.create_index("ix_daily_playbooks_status", "daily_playbooks", ["status"])

    op.create_table(
        "red_team_reviews",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("playbook_id", sa.Integer(), nullable=False),
        sa.Column("revision_round", sa.Integer(), nullable=False),
        sa.Column("verdict", sa.String(length=16), nullable=False),
        sa.Column("bear_case_summary", sa.Text(), nullable=False),
        sa.Column("flaws_found", sa.JSON(), nullable=False),
        sa.Column("required_hedges", sa.JSON(), nullable=False),
        sa.Column("referenced_lesson_ids", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["playbook_id"], ["daily_playbooks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_red_team_reviews_playbook_id", "red_team_reviews", ["playbook_id"])

    op.create_table(
        "lesson_learned_rules",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_playbook_id", sa.Integer(), nullable=True),
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("rule_text", sa.Text(), nullable=False),
        sa.Column("confidence_weight", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_playbook_id"], ["daily_playbooks.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_lesson_learned_rules_source_playbook_id", "lesson_learned_rules", ["source_playbook_id"]
    )
    op.create_index("ix_lesson_learned_rules_symbol", "lesson_learned_rules", ["symbol"])
    op.create_index("ix_lesson_learned_rules_is_active", "lesson_learned_rules", ["is_active"])

    op.create_table(
        "market_pulse_snapshots",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("trading_date", sa.Date(), nullable=False),
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("asset_prices", sa.JSON(), nullable=False),
        sa.Column("corr_xau_dxy", NUMERIC_MONEY, nullable=False),
        sa.Column("corr_xau_btc", NUMERIC_MONEY, nullable=False),
        sa.Column("corr_xau_equities", NUMERIC_MONEY, nullable=False),
        sa.Column("anomaly_detected", sa.Boolean(), nullable=False),
        sa.Column("anomaly_tags", sa.JSON(), nullable=False),
        sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_market_pulse_snapshots_trading_date", "market_pulse_snapshots", ["trading_date"]
    )
    op.create_index("ix_market_pulse_snapshots_symbol", "market_pulse_snapshots", ["symbol"])

    op.create_table(
        "agent_analysis_reports",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("trading_date", sa.Date(), nullable=False),
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("agent_type", sa.String(length=16), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("bias", sa.String(length=16), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("is_deterministic", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_agent_analysis_reports_trading_date", "agent_analysis_reports", ["trading_date"]
    )
    op.create_index("ix_agent_analysis_reports_symbol", "agent_analysis_reports", ["symbol"])
    op.create_index(
        "ix_agent_analysis_reports_agent_type", "agent_analysis_reports", ["agent_type"]
    )


def downgrade() -> None:
    op.drop_table("agent_analysis_reports")
    op.drop_table("market_pulse_snapshots")
    op.drop_table("lesson_learned_rules")
    op.drop_table("red_team_reviews")
    op.drop_table("daily_playbooks")
