"""Add location_accuracy to properties

Revision ID: 010
Revises: 009
Create Date: 2026-08-02

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "010"
down_revision: str | None = "009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("properties", sa.Column("location_accuracy", sa.String(20)))


def downgrade() -> None:
    op.drop_column("properties", "location_accuracy")
