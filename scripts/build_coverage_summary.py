"""
Materialise the "what data do we hold" summary the dashboard reads.

`/properties/coverage` computed this live: a DISTINCT ON over every valuation to
find the latest per property, then a percentile and a COUNT(DISTINCT h3_8) per
region — and it ran that 29.7-million-row sort **twice**, once for the region
breakdown and once for the property-type breakdown. At 2.4m sales that was slow
but survivable. At 29.6m it does not return, and the dashboard hangs.

Nothing about the answer changes between ingests, so it does not belong in a
request. Two small tables, rebuilt when data is loaded, turn a query that times
out into one that reads a few hundred rows.

    PYTHONPATH=src/backend python scripts/build_coverage_summary.py

Run it after any ingest. `load_price_paid_bulk.py` calls it automatically.
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "backend"))

from app.infrastructure.db.base import SessionLocal  # noqa: E402
from sqlalchemy import text  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

# The latest valuation per property, computed once and reused by both summaries
# rather than being sorted from scratch for each. Region lives in a different
# column per country: South African rows carry one source per municipality, UK
# rows share a Price Paid vintage and carry their district in `category`.
LATEST = """
    CREATE TEMP TABLE latest_valuation ON COMMIT DROP AS
    SELECT DISTINCT ON (v.property_id)
        v.property_id, v.market_value, v.source, v.category, v.roll_year,
        -- UK rows all share one source (a Price Paid vintage) and carry their
        -- district in `category`. This used to branch on a South African source
        -- prefix as well; that branch has nothing left to match.
        lower(v.category) AS region
    FROM property_valuations v
    ORDER BY v.property_id, v.valuation_date DESC
"""

BY_REGION = """
    CREATE TABLE coverage_by_region AS
    SELECT
        p.country_code,
        v.region AS municipality,
        count(*) AS properties,
        count(DISTINCT p.h3_8) AS h3_cells,
        min(v.market_value) AS min_value,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY v.market_value) AS median_value,
        max(v.market_value) AS max_value,
        min(v.roll_year) AS roll_year,
        -- The map's footprint for this region, built here rather than per
        -- request. /map/coverage used to compute these hulls on every call,
        -- which was tolerable over South Africa's 96,395 properties and takes
        -- 22 seconds over England and Wales' 15.7m — the same reason the
        -- repeat-sales index moved to ingest time. Nothing in the answer
        -- changes between loads.
        --
        -- A concave hull of the properties actually held, NOT an official
        -- boundary. Simplified so the GeoJSON stays small enough to serve 467
        -- of them, and the area is from the convex hull because a concave one
        -- understates the ground a district covers.
        round((st_area(st_convexhull(st_collect(p.location))::geography) / 1e6)::numeric)
            AS area_km2,
        st_y(st_centroid(st_collect(p.location))) AS centre_lat,
        st_x(st_centroid(st_collect(p.location))) AS centre_lng,
        st_asgeojson(st_simplify(st_concavehull(st_collect(p.location), 0.85), 0.002))
            AS hull
    FROM properties p
    JOIN latest_valuation v ON v.property_id = p.id
    WHERE p.location IS NOT NULL
    GROUP BY 1, 2
"""

BY_TYPE = """
    CREATE TABLE coverage_by_type AS
    SELECT
        p.country_code,
        p.property_type,
        count(*) AS n,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY v.market_value) AS median_value
    FROM properties p
    JOIN latest_valuation v ON v.property_id = p.id
    GROUP BY 1, 2
"""


def build() -> None:
    db = SessionLocal()
    # Sorting 29.7m rows is exactly what the 4h guard is not meant to catch.
    db.execute(text("SET statement_timeout = 0"))
    started = time.time()

    logger.info("finding the latest valuation per property...")
    db.execute(text(LATEST))
    n = db.execute(text("SELECT count(*) FROM latest_valuation")).scalar()
    logger.info("  %d properties (%.0fs)", n, time.time() - started)

    db.execute(text("CREATE INDEX ON latest_valuation (property_id)"))
    db.execute(text("ANALYZE latest_valuation"))

    for label, ddl, table in (
        ("region", BY_REGION, "coverage_by_region"),
        ("property type", BY_TYPE, "coverage_by_type"),
    ):
        db.execute(text(f"DROP TABLE IF EXISTS {table}"))
        db.execute(text(ddl))
        db.execute(text(f"CREATE INDEX ON {table} (country_code)"))
        rows = db.execute(text(f"SELECT count(*) FROM {table}")).scalar()
        logger.info("  %s: %d rows (%.0fs)", label, rows, time.time() - started)

    # One commit at the end: the temp table is ON COMMIT DROP, so committing
    # earlier would take it away before the summaries are built from it.
    db.commit()

    for row in db.execute(
        text(
            """
            SELECT country_code, count(*) regions, sum(properties) properties
            FROM coverage_by_region GROUP BY 1 ORDER BY 3 DESC
            """
        )
    ):
        logger.info(
            "  %s: %d regions, %d properties", row.country_code, row.regions, row.properties
        )
    logger.info("done in %.0fs", time.time() - started)


if __name__ == "__main__":
    build()
