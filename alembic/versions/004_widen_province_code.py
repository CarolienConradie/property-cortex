"""Widen province code column from String(2) to String(5)

Revision ID: 004
Revises: 003
Create Date: 2026-07-29

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "004"
down_revision: str | None = "003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("provinces", "code", type_=sa.String(5))
    op.alter_column("municipalities", "province_code", type_=sa.String(5))
    op.alter_column("suburbs", "province_code", type_=sa.String(5))
    op.alter_column("census_data", "province_code", type_=sa.String(5))


def downgrade() -> None:
    op.alter_column("census_data", "province_code", type_=sa.String(2))
    op.alter_column("suburbs", "province_code", type_=sa.String(2))
    op.alter_column("municipalities", "province_code", type_=sa.String(2))
    op.alter_column("provinces", "code", type_=sa.String(2))
