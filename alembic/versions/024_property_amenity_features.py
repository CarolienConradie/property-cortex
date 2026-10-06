"""Bring property_amenity_features under Alembic.

Migration 019 brought the script-created derived tables under Alembic and missed
this one. It is the only table the valuation serving query joins that no
migration creates, so on any database built the documented way — clone, migrate,
run the app — `GET /ml/valuation/{id}` did not answer 404 or 503. It raised:

    psycopg.errors.UndefinedTable:
        relation "property_amenity_features" does not exist

which FastAPI turns into a 500. That is almost certainly the 500 this endpoint
was reported to return, and it could not be reproduced against a developer
database because there the build script had already created the table by hand.

The columns match what scripts/build_amenity_features.py writes, including the
four distance columns (beach, viewpoint, waterfront, nature) that are built and
stored but are not in the model's feature list. Creating it empty is correct:
every join to it is a LEFT JOIN and the serving code falls back to the medians
the model was fitted on, so an unpopulated table costs accuracy rather than
availability.

Revision ID: 024
Revises: 023
"""

from alembic import op

revision = "024"
down_revision = "023"
branch_labels = None
depends_on = None

DISTANCE_COLUMNS = (
    "education",
    "health",
    "retail",
    "food",
    "recreation",
    "transport",
    "finance",
    "safety",
    "community",
    "rail",
    "beach",
    "viewpoint",
    "waterfront",
    "nature",
)


def upgrade() -> None:
    distances = ",\n            ".join(
        f"dist_{name}_m DOUBLE PRECISION" for name in DISTANCE_COLUMNS
    )
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS property_amenity_features (
            property_id UUID PRIMARY KEY REFERENCES properties(id) ON DELETE CASCADE,
            {distances},
            amenity_count_1km BIGINT,
            amenity_count_2km BIGINT,
            nearest_amenity_m DOUBLE PRECISION
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS property_amenity_features")
