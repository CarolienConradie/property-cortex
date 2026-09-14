"""Building footprints, parcel outlines, and the per-property features built from them.

The South African rolls give the model land extent and location, and — since the
roll-category work — whether a plot is built on. They say nothing about what stands
there: a cottage and a mansion on the same size of erf look identical to the model,
which is why it compresses its predictions toward the middle of the market.

Three tables close part of that gap:

  building_footprints        Google Open Buildings v3 detections (CC BY 4.0 /
                             ODbL), loaded by scripts/load_open_buildings.py.
                             Confidence is kept, not pre-filtered: in tile 1dd
                             the published 90%-precision threshold keeps 1,145 of
                             3.29m detections, so the threshold is a modelling
                             choice made at feature-build time, not at load.
  parcel_geometries          The cadastral outline of each property's parcel,
                             from the same municipal ArcGIS services the roll
                             ingest reads, loaded by scripts/load_parcel_geometries.py.
                             The roll ingest stores only a centre point, and a
                             building cannot be assigned to a parcel from a point.
  property_building_features Per-property aggregates of the buildings inside the
                             parcel, built by scripts/build_building_features.py.

All three have fixed schemas, so they are migrations rather than script-made
tables (see migration 019 for why that distinction is kept).

Revision ID: 021
Revises: 020
"""

from alembic import op

revision = "021"
down_revision = "020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS building_footprints (
            id          BIGSERIAL PRIMARY KEY,
            geom        geometry(MultiPolygon, 4326) NOT NULL,
            centre      geometry(Point, 4326) NOT NULL,
            area_m2     DOUBLE PRECISION NOT NULL,
            confidence  REAL NOT NULL,
            s2_tile     TEXT NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_building_footprints_centre "
        "ON building_footprints USING gist (centre)"
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS parcel_geometries (
            property_id UUID PRIMARY KEY REFERENCES properties(id) ON DELETE CASCADE,
            geom        geometry(MultiPolygon, 4326) NOT NULL,
            area_m2     DOUBLE PRECISION NOT NULL,
            match       TEXT NOT NULL,
            source      TEXT NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_parcel_geometries_geom "
        "ON parcel_geometries USING gist (geom)"
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS property_building_features (
            property_id          UUID PRIMARY KEY REFERENCES properties(id) ON DELETE CASCADE,
            min_confidence       REAL NOT NULL,
            building_count       INTEGER NOT NULL,
            building_footprint_m2 DOUBLE PRECISION NOT NULL,
            largest_building_m2  DOUBLE PRECISION NOT NULL,
            footprint_ratio      DOUBLE PRECISION,
            built_at             TIMESTAMP NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS property_building_features")
    op.execute("DROP TABLE IF EXISTS parcel_geometries")
    op.execute("DROP TABLE IF EXISTS building_footprints")
