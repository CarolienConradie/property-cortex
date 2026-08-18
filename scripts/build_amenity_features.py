"""
Materialise distance-to-amenity features for every property.

Computing these inside the training query costs minutes per run, so they are
built once into property_amenity_features and joined.

Unlike the neighbourhood price level, these features carry no leakage risk:
they are derived from OpenStreetMap geography, not from the target, so a
property's amenity distances are identical whether it sits in the training or
the test fold. No fold-awareness is required.

    PYTHONPATH=src/backend python scripts/build_amenity_features.py
"""

import logging
import time

from app.infrastructure.db.base import SessionLocal
from sqlalchemy import text

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

CATEGORIES = [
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
]

CREATE_TABLE = """
CREATE TABLE property_amenity_features (
    property_id UUID PRIMARY KEY REFERENCES properties(id) ON DELETE CASCADE,
    {distance_columns},
    amenity_count_1km INTEGER,
    amenity_count_2km INTEGER,
    nearest_amenity_m DOUBLE PRECISION,
    built_at TIMESTAMP DEFAULT now()
)
"""


def main() -> None:
    db = SessionLocal()

    distance_columns = ",\n    ".join(f"dist_{c}_m DOUBLE PRECISION" for c in CATEGORIES)
    # Dropped rather than IF NOT EXISTS: adding an amenity category adds a
    # column, and a pre-existing table from an earlier category list would be
    # missing it. The table is derived data and is rebuilt in full each run.
    db.execute(text("DROP TABLE IF EXISTS property_amenity_features"))
    db.execute(text(CREATE_TABLE.format(distance_columns=distance_columns)))
    db.execute(
        text("CREATE INDEX IF NOT EXISTS idx_amenities_loc_gist ON amenities USING gist(location)")
    )
    db.commit()

    n_amenities = db.execute(text("SELECT count(*) FROM amenities")).scalar()
    if not n_amenities:
        raise SystemExit("No amenities loaded. Run scripts/load_osm_amenities.py first.")
    logger.info("building features against %d amenities", n_amenities)

    nearest_selects = ",\n        ".join(
        f"""(SELECT ST_Distance(a.location::geography, p.location::geography)
             FROM amenities a WHERE a.category = '{c}'
             ORDER BY a.location <-> p.location LIMIT 1) AS dist_{c}_m"""
        for c in CATEGORIES
    )
    columns = ", ".join(f"dist_{c}_m" for c in CATEGORIES)

    started = time.time()
    db.execute(
        text(
            f"""
            INSERT INTO property_amenity_features
                (property_id, {columns}, amenity_count_1km, amenity_count_2km,
                 nearest_amenity_m)
            SELECT
                p.id,
                {nearest_selects},
                (SELECT count(*) FROM amenities a
                   WHERE ST_DWithin(a.location::geography, p.location::geography, 1000)),
                (SELECT count(*) FROM amenities a
                   WHERE ST_DWithin(a.location::geography, p.location::geography, 2000)),
                (SELECT ST_Distance(a.location::geography, p.location::geography)
                   FROM amenities a ORDER BY a.location <-> p.location LIMIT 1)
            FROM properties p
            """
        )
    )
    db.commit()
    logger.info("built in %.0fs", time.time() - started)

    summary = (
        db.execute(
            text(
                f"""
            SELECT count(*) AS n,
                   round(avg(amenity_count_1km), 1) AS avg_1km,
                   round(avg(nearest_amenity_m)) AS avg_nearest_m,
                   {", ".join(f"round(avg(dist_{c}_m)) AS {c}" for c in CATEGORIES)}
            FROM property_amenity_features
            """
            )
        )
        .mappings()
        .one()
    )

    logger.info("\n%d properties", summary["n"])
    logger.info("  mean amenities within 1km : %s", summary["avg_1km"])
    logger.info("  mean distance to nearest  : %s m", summary["avg_nearest_m"])
    for category in CATEGORIES:
        logger.info("  mean distance to %-11s: %s m", category, summary[category])


if __name__ == "__main__":
    main()
