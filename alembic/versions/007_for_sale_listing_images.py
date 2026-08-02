"""Add image_url to for_sale_listings

Revision ID: 007
Revises: 006
Create Date: 2026-07-31

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "007"
down_revision: str | None = "006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("for_sale_listings", sa.Column("image_url", sa.String(1000)))


def downgrade() -> None:
    op.drop_column("for_sale_listings", "image_url")
