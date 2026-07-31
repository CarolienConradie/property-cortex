"""Create for_sale_listings table

Revision ID: 005
Revises: 004
Create Date: 2026-07-30

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "005"
down_revision: str | None = "004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "for_sale_listings",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("property_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("properties.id")),
        sa.Column("listing_id", sa.String(100), nullable=False, unique=True),
        sa.Column("title", sa.String(500)),
        sa.Column("description", sa.String(500)),
        sa.Column("price", sa.Numeric(14, 2), nullable=False),
        sa.Column("bedrooms", sa.Integer),
        sa.Column("bathrooms", sa.Integer),
        sa.Column("parking", sa.Integer),
        sa.Column("floor_area_sq_m", sa.Numeric(10, 2)),
        sa.Column("erf_size_sq_m", sa.Numeric(10, 2)),
        sa.Column("address", sa.String(500)),
        sa.Column("suburb", sa.String(200)),
        sa.Column("city", sa.String(100)),
        sa.Column("province", sa.String(100)),
        sa.Column("latitude", sa.Numeric(10, 7)),
        sa.Column("longitude", sa.Numeric(10, 7)),
        sa.Column("listing_url", sa.String(1000)),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("listing_date", sa.Date, nullable=False),
        sa.Column("is_active", sa.Boolean, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("idx_fsl_property_id", "for_sale_listings", ["property_id"])
    op.create_index("idx_fsl_listing_id", "for_sale_listings", ["listing_id"], unique=True)
    op.create_index("idx_fsl_suburb", "for_sale_listings", ["suburb"])
    op.create_index("idx_fsl_price", "for_sale_listings", ["price"])
    op.create_index("idx_fsl_date", "for_sale_listings", ["listing_date"])


def downgrade() -> None:
    op.drop_table("for_sale_listings")
