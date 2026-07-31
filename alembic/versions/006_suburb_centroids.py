"""Add latitude/longitude centroids to suburbs

Revision ID: 006
Revises: 005
Create Date: 2026-07-31

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "006"
down_revision: str | None = "005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CENTROIDS = {
    "CPT-CBD": (-33.9249, 18.4241),
    "CPT-GBA": (-33.9067, 18.4042),
    "CPT-WTC": (-33.9036, 18.4100),
    "CPT-SEA": (-33.9167, 18.3833),
    "CPT-CSN": (-33.9513, 18.3826),
    "CPT-RND": (-33.9632, 18.4744),
    "CPT-NWT": (-33.9785, 18.4506),
    "CPT-CRH": (-33.9797, 18.4656),
}


def upgrade() -> None:
    op.add_column("suburbs", sa.Column("latitude", sa.Numeric(10, 7), nullable=True))
    op.add_column("suburbs", sa.Column("longitude", sa.Numeric(10, 7), nullable=True))
    for code, (lat, lon) in CENTROIDS.items():
        op.execute(
            sa.text(
                "UPDATE suburbs SET latitude = :lat, longitude = :lon WHERE code = :code"
            ).bindparams(lat=lat, lon=lon, code=code)
        )


def downgrade() -> None:
    op.drop_column("suburbs", "longitude")
    op.drop_column("suburbs", "latitude")
