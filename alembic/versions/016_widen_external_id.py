"""Widen properties.sg_code_21 to hold non-South-African identifiers

sg_code_21 was sized for exactly one thing: a South African 21-digit Surveyor
General code. It is really the source's unique identifier for a property, and
other countries key differently — a UK Land Registry transaction is a GUID,
which does not fit in 21 characters.

The column keeps its name to avoid churning every query that references it, but
it is now documented as a source-scoped external id.

Revision ID: 016
Revises: 015
"""

import sqlalchemy as sa

from alembic import op

revision: str = "016"
down_revision: str | None = "015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "properties",
        "sg_code_21",
        existing_type=sa.String(length=21),
        type_=sa.String(length=64),
        existing_nullable=False,
    )


def downgrade() -> None:
    # Only safe while every row is still a 21-character SG code.
    op.alter_column(
        "properties",
        "sg_code_21",
        existing_type=sa.String(length=64),
        type_=sa.String(length=21),
        existing_nullable=False,
    )
