"""Add data quality tables: data_quality_runs, data_quality_expectation_results

Revision ID: 003
Revises: 002
Create Date: 2026-07-29

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "003"
down_revision: str | None = "002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "data_quality_runs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("suite_name", sa.String(100), nullable=False),
        sa.Column("pipeline_name", sa.String(100)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("run_started_at", sa.DateTime, nullable=False),
        sa.Column("run_completed_at", sa.DateTime),
        sa.Column("total_expectations", sa.Integer, server_default=sa.text("0")),
        sa.Column("successful_expectations", sa.Integer, server_default=sa.text("0")),
        sa.Column("failed_expectations", sa.Integer, server_default=sa.text("0")),
        sa.Column("success_percent", sa.Float, server_default=sa.text("100.0")),
        sa.Column("batch_id", sa.String(100)),
        sa.Column("meta", postgresql.JSON),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_dq_run_suite", "data_quality_runs", ["suite_name"])
    op.create_index("idx_dq_run_status", "data_quality_runs", ["status"])
    op.create_index("idx_dq_run_created", "data_quality_runs", ["created_at"])
    op.create_index("idx_dq_run_pipeline", "data_quality_runs", ["pipeline_name"])

    op.create_table(
        "data_quality_expectation_results",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("data_quality_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expectation_type", sa.String(200), nullable=False),
        sa.Column("column", sa.String(200)),
        sa.Column("kwargs", postgresql.JSON),
        sa.Column("result", postgresql.JSON),
        sa.Column("success", sa.Boolean, server_default=sa.text("false")),
        sa.Column("unexpected_count", sa.Integer),
        sa.Column("unexpected_percent", sa.Float),
        sa.Column("partial_unexpected_list", postgresql.JSON),
    )
    op.create_index("idx_dq_expectation_run", "data_quality_expectation_results", ["run_id"])
    op.create_index(
        "idx_dq_expectation_type", "data_quality_expectation_results", ["expectation_type"]
    )


def downgrade() -> None:
    op.drop_table("data_quality_expectation_results")
    op.drop_table("data_quality_runs")
