"""Add flood_zones table

Revision ID: 009
Revises: 008
Create Date: 2026-08-02

"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa

from alembic import op

revision: str = "009"
down_revision: str | None = "008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "flood_zones",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("feature_type", sa.String(20), nullable=False),
        sa.Column("name", sa.String(200)),
        sa.Column("description", sa.String(200)),
        sa.Column("catchment", sa.String(40)),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("geometry", geoalchemy2.Geometry(srid=4326), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_flood_zones_geom", "flood_zones", ["geometry"], postgresql_using="gist")


def downgrade() -> None:
    op.drop_index("idx_flood_zones_geom", table_name="flood_zones")
    op.drop_table("flood_zones")
