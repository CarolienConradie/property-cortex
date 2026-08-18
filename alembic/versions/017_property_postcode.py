"""Add postcode to properties

EPC certificates join to properties on postcode plus house number, and users
search by postcode. The UK ingest hashed the postcode into the address key
without keeping it, which made both impossible.

Revision ID: 017
Revises: 016
"""

import sqlalchemy as sa

from alembic import op

revision: str = "017"
down_revision: str | None = "016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("properties", sa.Column("postcode", sa.String(length=12), nullable=True))
    op.create_index("idx_properties_postcode", "properties", ["postcode"])


def downgrade() -> None:
    op.drop_index("idx_properties_postcode", table_name="properties")
    op.drop_column("properties", "postcode")
