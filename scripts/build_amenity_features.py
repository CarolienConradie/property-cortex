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

# Countries whose coordinates are accurate enough for a per-property distance.
# South African rows are parcel centroids from the valuation roll; UK rows are
# postcode centroids and are already coarser than an H3-9 cell.
EXACT_COUNTRIES = ["ZA"]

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

    # Computed per H3 resolution-9 cell (~0.1 km2) rather than per property.
    # A per-property build over 490,762 rows and 15 categories is ~7.4M nearest-
    # neighbour lookups and ran for over an hour without finishing; there are
    # only 16,228 cells, which is roughly 30x less work. The precision given up
    # is smaller than the error already present in the positions themselves —
    # UK coordinates are postcode centroids, not parcels.
    # Two paths, chosen by how accurate the source coordinates actually are.
    #
    # South African properties sit on parcel centroids from the valuation roll,
    # so distance is computed per property and is exact. UK properties sit on
    # POSTCODE centroids from postcodes.io — a postcode is coarser than an H3-9
    # cell (~0.1 km2), so computing per property there would be false precision
    # at 69x the cost. Measured: 43 minutes per-property against 0.6 minutes
    # per-cell across 490,762 rows.
    def nearest(alias: str) -> str:
        return ",\n        ".join(
            f"""(SELECT ST_Distance(a.location::geography, {alias}::geography)
                 FROM amenities a WHERE a.category = '{cat}'
                 ORDER BY a.location <-> {alias} LIMIT 1) AS dist_{cat}_m"""
            for cat in CATEGORIES
        )

    def counts(alias: str) -> str:
        # Aliased explicitly: CREATE TABLE AS takes its column names from the
        # select list, and unnamed scalar subqueries would collide.
        return f"""
                (SELECT count(*) FROM amenities a
                   WHERE ST_DWithin(a.location::geography, {alias}::geography, 1000))
                   AS amenity_count_1km,
                (SELECT count(*) FROM amenities a
                   WHERE ST_DWithin(a.location::geography, {alias}::geography, 2000))
                   AS amenity_count_2km,
                (SELECT ST_Distance(a.location::geography, {alias}::geography)
                   FROM amenities a ORDER BY a.location <-> {alias} LIMIT 1)
                   AS nearest_amenity_m"""

    columns = ", ".join(f"dist_{cat}_m" for cat in CATEGORIES)
    started = time.time()

    # --- exact, for parcel-accurate coordinates -----------------------------
    exact = db.execute(
        text(
            f"""
            INSERT INTO property_amenity_features
                (property_id, {columns}, amenity_count_1km, amenity_count_2km,
                 nearest_amenity_m)
            SELECT p.id,
                {nearest("p.location")},
                {counts("p.location")}
            FROM properties p
            WHERE p.country_code = ANY(:exact_countries)
            """
        ),
        {"exact_countries": EXACT_COUNTRIES},
    ).rowcount
    db.commit()
    logger.info("  %d properties at parcel precision (%.0fs)", exact, time.time() - started)

    # --- per H3-9 cell, for postcode-centroid coordinates -------------------
    db.execute(text("DROP TABLE IF EXISTS h3_amenity_features"))
    db.execute(
        text(
            f"""
            CREATE TABLE h3_amenity_features AS
            WITH cells AS (
                SELECT h3_9,
                       ST_SetSRID(ST_MakePoint(avg(longitude), avg(latitude)), 4326) AS centre
                FROM properties
                WHERE h3_9 IS NOT NULL AND NOT (country_code = ANY(:exact_countries))
                GROUP BY h3_9
            )
            SELECT c.h3_9,
                {nearest("c.centre")},
                {counts("c.centre")}
            FROM cells c
            """
        ),
        {"exact_countries": EXACT_COUNTRIES},
    )
    db.execute(text("CREATE UNIQUE INDEX idx_h3_amenity ON h3_amenity_features (h3_9)"))
    db.commit()

    approx = db.execute(
        text(
            f"""
            INSERT INTO property_amenity_features
                (property_id, {columns}, amenity_count_1km, amenity_count_2km,
                 nearest_amenity_m)
            SELECT p.id, {columns}, h.amenity_count_1km, h.amenity_count_2km,
                   h.nearest_amenity_m
            FROM properties p
            JOIN h3_amenity_features h ON h.h3_9 = p.h3_9
            WHERE NOT (p.country_code = ANY(:exact_countries))
            """
        ),
        {"exact_countries": EXACT_COUNTRIES},
    ).rowcount
    db.commit()
    logger.info("  %d properties at cell precision, %.0fs total", approx, time.time() - started)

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
