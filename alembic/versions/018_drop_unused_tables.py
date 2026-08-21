"""Drop the eighteen tables nothing ever wrote to.

An audit of the database found 24 tables holding zero rows. Eighteen of them
were never populated by anything: their pipelines existed but had never been
run, while API endpoints, map layers and README claims presented them as working
features. `/market/overview` was the clearest case — one real number beside
three zeros formatted to look like statistics.

Empty schema is not free. `properties.suburb_code` pointed at a `suburbs` table
with no rows, so property search joined it for a name that was always null and
searched it for a value that could never match — free-text search silently
returned nothing but ID prefixes until this was found.

Kept deliberately, though also empty:
  api_keys, system_logs        real features with no rows yet
  document_embeddings          the RAG index, rebuilt on demand
  data_quality_runs, ...       written by PipelineBase on every ingest

Revision ID: 018
Revises: 017
"""

from alembic import op

revision = "018"
down_revision = "017"
branch_labels = None
depends_on = None

# Ordered so dependents go before their referents; CASCADE covers the rest.
TABLES = [
    "for_sale_listings",
    "rental_listings",
    "property_sales",
    "ml_predictions",
    "investment_scores",
    "neighbourhood_clusters",
    "crime_records",
    "economic_indicators",
    "census_data",
    "weather_records",
    "suburb_wind_scores",
    "police_station_suburbs",
    "flood_zones",
    "fire_risk_zones",
    "public_transport_stops",
    "roads",
    "streets",
    "suburbs",
]


def upgrade() -> None:
    # The foreign keys go first: dropping a referenced table needs an exclusive
    # lock on every table pointing at it, and `properties` is large.
    op.execute("ALTER TABLE properties DROP COLUMN IF EXISTS suburb_code")
    op.execute("ALTER TABLE properties DROP COLUMN IF EXISTS street_code")
    op.execute("ALTER TABLE amenities DROP COLUMN IF EXISTS suburb_code")

    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")


def downgrade() -> None:
    # Deliberately not reversible. These tables held no data, so recreating them
    # would restore empty structure and nothing else; the definitions are in
    # git history if they are ever genuinely wanted back.
    raise NotImplementedError(
        "018 drops empty, unused tables and is not reversible. "
        "Recover the model definitions from git history if needed."
    )
