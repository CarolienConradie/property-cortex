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
    # Only the mappings whose suburb actually exists.
    #
    # This was a bulk_insert, and it made the whole migration chain unreplayable:
    # the six suburb codes below came from a seed script that no longer exists,
    # so on a database built from scratch every row violated the foreign key and
    # `alembic upgrade head` died here. Nobody noticed because the test suite
    # built its schema with Base.metadata.create_all and never ran a migration —
    # which is also why five tables the API queries ended up created ad hoc by
    # scripts instead of by migrations.
    #
    # Migration 018 drops this table and `suburbs` ten revisions later, so on a
    # fresh database this seed inserts nothing and should not: it is historical
    # data for a feature that no longer exists. On a database that already has
    # the rows, the INSERT ... SELECT is a no-op for the same reason bulk_insert
    # was before.
    op.execute(
        sa.text(
            """
            INSERT INTO police_station_suburbs (police_station, suburb_code)
            SELECT v.station, v.code
            FROM (VALUES {values}) AS v(station, code)
            WHERE EXISTS (SELECT 1 FROM suburbs s WHERE s.code = v.code)
            """.format(
                values=", ".join(
                    f"('{station}', '{code}')" for station, code in STATION_SUBURB_MAPPING
                )
            )
        )
    )


def downgrade() -> None:
    op.drop_table("police_station_suburbs")
