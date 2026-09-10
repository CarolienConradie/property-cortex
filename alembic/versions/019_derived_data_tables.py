"""Bring the script-created tables under Alembic.

Five tables the running API queries existed in neither a migration nor a
SQLAlchemy model. They were created ad hoc, the first time somebody happened to
run the right script, which meant a database built from `alembic upgrade head`
was missing them and `/recommender/recommendations` and `/admin/data-sources`
failed with UndefinedTable rather than with anything a reader could act on.

Three of them have a fixed schema and belong here:

  postcode_lookup                ONS Postcode Directory centroids, the offline
                                 geocoder for UK ingest
  property_environment_features  distance to coast, elevation, terrain roughness
  h3_elevation                   the Open-Meteo elevation cache, keyed by cell,
                                 so a re-run resumes instead of re-fetching

Two are deliberately NOT here. `h3_amenity_features` and the
`property_amenity_features` view are `CREATE TABLE AS` outputs whose column list
is a function of the amenity category list in scripts/build_amenity_features.py
— adding a category adds a column, and the script drops and rebuilds them for
exactly that reason. They are build artifacts like the fitted model, not schema,
so pinning their shape in a migration would only give two places to change.
`api/v1/recommender.py` now checks for them and returns a 503 naming the script,
the same way `api/v1/ml.py` already does for an untrained model.

`feature_store` is not here either: its columns are suburb, crime and economic
aggregates from tables migration 018 removed, and the pipelines that write and
read it are no longer registered.

The loader scripts keep their own DDL. `load_onspd.py` drops and recreates
postcode_lookup because a new ONSPD release retires postcodes as well as adding
them, and build_environment_features.py already uses IF NOT EXISTS. Both stay
compatible with a database where this migration has run.

Revision ID: 019
Revises: 018
"""

from alembic import op

revision = "019"
down_revision = "018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS postcode_lookup (
            postcode      text PRIMARY KEY,
            latitude      double precision,
            longitude     double precision,
            country_code  text,
            terminated    boolean NOT NULL DEFAULT false
        )
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS property_environment_features (
            property_id         UUID PRIMARY KEY REFERENCES properties(id) ON DELETE CASCADE,
            dist_coast_m        DOUBLE PRECISION,
            elevation_m         DOUBLE PRECISION,
            terrain_roughness_m DOUBLE PRECISION,
            built_at            TIMESTAMP DEFAULT now()
        )
        """
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS h3_elevation (
            h3_9        VARCHAR(20) PRIMARY KEY,
            elevation_m FLOAT
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS property_environment_features")
    op.execute("DROP TABLE IF EXISTS h3_elevation")
    op.execute("DROP TABLE IF EXISTS postcode_lookup")
