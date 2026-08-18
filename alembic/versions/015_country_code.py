"""Add country_code to properties

The platform started as South Africa only, so country was implicit. Adding a
second country (UK) makes it explicit: every query that scopes to a market
filters on this column rather than inferring the country from a valuation
source string.

Revision ID: 015
Revises: 014
"""

import sqlalchemy as sa

from alembic import op

revision: str = "015"
down_revision: str | None = "014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "properties",
        sa.Column("country_code", sa.String(length=2), nullable=False, server_default="ZA"),
    )
    op.create_index("idx_properties_country", "properties", ["country_code"])
    # Everything ingested before this migration is South African.
    op.execute("UPDATE properties SET country_code = 'ZA' WHERE country_code IS NULL")


def downgrade() -> None:
    op.drop_index("idx_properties_country", table_name="properties")
    op.drop_column("properties", "country_code")
