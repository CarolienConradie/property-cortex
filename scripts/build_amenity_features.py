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

import argparse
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

CREATE_EXACT_TABLE = """
CREATE TABLE property_amenity_exact (
    property_id UUID PRIMARY KEY REFERENCES properties(id) ON DELETE CASCADE,
    {distance_columns},
    amenity_count_1km INTEGER,
    amenity_count_2km INTEGER,
    nearest_amenity_m DOUBLE PRECISION,
    built_at TIMESTAMP DEFAULT now()
)
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--only",
        choices=["exact", "cells"],
        help="rebuild just one path. 'exact' is the per-property build for "
        "parcel-accurate countries (ZA); 'cells' is the per-H3-cell build for "
        "postcode-centroid countries (GB) and takes about an hour. Use this "
        "when only one country's amenities have changed — rebuilding the other "
        "recomputes work that is already correct.",
    )
    args = parser.parse_args()
    build_exact = args.only in (None, "exact")
    build_cells = args.only in (None, "cells")

    db = SessionLocal()
    # Measured at tens of minutes for 298,096 cells and once, before Postgres was
    # tuned, at over nine hours. property_cortex carries statement_timeout = 4h to
    # stop a runaway analytical query (scripts/tune_databases.sql); a derived-table
    # build is not what that guard is for, so it opts out by name.
    db.execute(text("SET statement_timeout = 0"))

    distance_columns = ",\n    ".join(f"dist_{c}_m DOUBLE PRECISION" for c in CATEGORIES)

    # property_amenity_features used to be a materialised per-property table and
    # is now a view, so a database built by an older revision still has a TABLE
    # under that name. `DROP VIEW IF EXISTS` does not help there — IF EXISTS
    # suppresses "missing", not "wrong type" — so ask the catalog which it is.
    # It is recreated at the end either way.
    relkind = db.execute(
        text("SELECT relkind FROM pg_class WHERE relname = 'property_amenity_features'")
    ).scalar()
    if relkind == "v":
        db.execute(text("DROP VIEW property_amenity_features CASCADE"))
    elif relkind is not None:
        db.execute(text("DROP TABLE property_amenity_features CASCADE"))

    if build_exact:
        # Dropped rather than IF NOT EXISTS: adding an amenity category adds a
        # column, and a table left from an earlier category list would be missing
        # it. Safe here because this path is about to repopulate it in full.
        db.execute(text("DROP TABLE IF EXISTS property_amenity_exact"))
        db.execute(text(CREATE_EXACT_TABLE.format(distance_columns=distance_columns)))
    else:
        # --only=cells must not touch the other country's data. Create the table
        # only if it is genuinely absent, so the view has something to union.
        db.execute(
            text(
                CREATE_EXACT_TABLE.format(distance_columns=distance_columns).replace(
                    "CREATE TABLE", "CREATE TABLE IF NOT EXISTS"
                )
            )
        )
    db.execute(
        text("CREATE INDEX IF NOT EXISTS idx_amenities_loc_gist ON amenities USING gist(location)")
    )
    # The nearest-neighbour lookups use the geometry index above via `<->`, but
    # the "amenities within 1km/2km" counts call ST_DWithin on a GEOGRAPHY cast,
    # and a geometry index cannot serve that. Without this expression index each
    # count is a sequential scan of the whole amenity table: measured at 189ms
    # per property against 125k amenities, which is ~10 hours for South Africa
    # alone and gets worse in proportion to the amenity count. With it, the
    # planner's estimated cost for one count drops from 1,572,743 to 216.
    db.execute(
        text(
            "CREATE INDEX IF NOT EXISTS idx_amenities_geog "
            "ON amenities USING gist ((location::geography))"
        )
    )
    db.execute(text("ANALYZE amenities"))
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
    if build_exact:
        exact = db.execute(
            text(
                f"""
                INSERT INTO property_amenity_exact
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
    if build_cells:
        db.execute(text("DROP TABLE IF EXISTS h3_amenity_features CASCADE"))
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

    # No fan-out. Writing one row per property was what made this job take hours:
    # the geometry is cheap (113k cells at ~0.3ms a lookup) but materialising
    # 1.5m rows — and 12m once England and Wales are loaded — is not, and the
    # result is 36 identical rows per cell. A view joins on the H3 column
    # instead, which is a hash join on an indexed key and costs nothing at read
    # time. Consumers see the same columns they always did.
    # A view definition cannot carry a bind parameter — Postgres has no way to
    # type it, and the stored definition has to be static. EXACT_COUNTRIES is a
    # module constant, not user input, so it is inlined as a quoted literal.
    exact_literal = ", ".join("'" + c.replace("'", "''") + "'" for c in EXACT_COUNTRIES)
    db.execute(
        text(
            f"""
            CREATE VIEW property_amenity_features AS
            SELECT property_id, {columns}, amenity_count_1km, amenity_count_2km,
                   nearest_amenity_m
            FROM property_amenity_exact
            UNION ALL
            SELECT p.id AS property_id, {columns}, h.amenity_count_1km,
                   h.amenity_count_2km, h.nearest_amenity_m
            FROM properties p
            JOIN h3_amenity_features h ON h.h3_9 = p.h3_9
            WHERE NOT (p.country_code = ANY(ARRAY[{exact_literal}]))
            """
        )
    )
    db.commit()

    approx = db.execute(
        text(
            """
            SELECT count(*) FROM properties p
            JOIN h3_amenity_features h ON h.h3_9 = p.h3_9
            WHERE NOT (p.country_code = ANY(:exact_countries))
            """
        ),
        {"exact_countries": EXACT_COUNTRIES},
    ).scalar()
    logger.info(
        "  %d properties resolved through %d cells, %.0fs total",
        approx,
        db.execute(text("SELECT count(*) FROM h3_amenity_features")).scalar(),
        time.time() - started,
    )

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
