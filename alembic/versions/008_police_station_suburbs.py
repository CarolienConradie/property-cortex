"""Add police_station_suburbs mapping table

Revision ID: 008
Revises: 007
Create Date: 2026-08-02

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "008"
down_revision: str | None = "007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATION_SUBURB_MAPPING = [
    ("Cape Town Central", "CPT-CBD"),
    ("Sea Point", "CPT-SEA"),
    ("Camps Bay", "CPT-CSN"),
    ("Rondebosch", "CPT-RND"),
    ("Claremont", "CPT-CRH"),
    ("Newlands East", "CPT-NWT"),
]


def upgrade() -> None:
    op.create_table(
        "police_station_suburbs",
        sa.Column("police_station", sa.String(200), primary_key=True),
        sa.Column("suburb_code", sa.String(20), sa.ForeignKey("suburbs.code"), nullable=False),
    )
    op.bulk_insert(
        sa.table(
            "police_station_suburbs",
            sa.column("police_station", sa.String(200)),
            sa.column("suburb_code", sa.String(20)),
        ),
        [{"police_station": s, "suburb_code": c} for s, c in STATION_SUBURB_MAPPING],
    )


def downgrade() -> None:
    op.drop_table("police_station_suburbs")
