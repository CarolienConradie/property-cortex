"""Add fire_risk_zones table

Revision ID: 013
Revises: 012
Create Date: 2026-08-02

Wildfire (veldfire) risk zones — vegetated wildland areas that drive Cape Town's
fire season, stored as polygons with a categorical risk level.
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa

from alembic import op

revision: str = "013"
down_revision: str | None = "012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fire_risk_zones",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(200)),
        sa.Column("veg_type", sa.String(40), nullable=False),
        sa.Column("risk_level", sa.String(20), nullable=False),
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
    op.create_index(
        "idx_fire_risk_zones_geom", "fire_risk_zones", ["geometry"], postgresql_using="gist"
    )


def downgrade() -> None:
    op.drop_index("idx_fire_risk_zones_geom", table_name="fire_risk_zones")
    op.drop_table("fire_risk_zones")
