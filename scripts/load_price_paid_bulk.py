"""
Load the whole Price Paid file into Postgres with COPY and set-based SQL.

`LandRegistryPipeline` reads the CSV into a list of dicts, transforms that into
a second list and a DataFrame, then loops row by row through the ORM — and in
`load()` it pulls every existing property into a dict and every existing sale
into a set to deduplicate. That is fine for a few hundred thousand sales and
structurally impossible for England and Wales:

    29,619,600 eligible sales
    ~15GB of Python dicts before the DataFrame is built
    plus an in-memory set of every sale already stored
    plus one INSERT round trip per row

The pipeline is kept for the district subset, where it is a reasonable shape and
its tests cover it. This script exists for the national load, where the only
workable approach is to let the database do the work:

    1. COPY the raw CSV into an unlogged staging table (no per-row round trips)
    2. Derive the address key, coordinates and H3 cells in SQL
    3. INSERT ... SELECT the distinct addresses, then the sales

Memory stays flat regardless of file size, because no row is ever held in Python.

Geocoding joins `postcode_lookup` (see load_onspd.py) and H3 indices come from
the `h3` Postgres extension, which returns cells identical to the Python library
the rest of the project uses — verified on a London point at resolution 9.

    PYTHONPATH=src/backend python scripts/load_price_paid_bulk.py
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "backend"))

from app.infrastructure.db.base import SessionLocal  # noqa: E402
from sqlalchemy import text  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

CSV_PATH = Path("data/raw/uk/pp-complete.csv")
SOURCE_TAG = "land_registry_complete"
COUNTRY_CODE = "GB"

# Category A is a standard price-paid transfer. Category B covers repossessions,
# buy-to-lets and transfers not at full market value, which would bias the target
# downwards if trained on.
MARKET_CATEGORY = "A"

STAGE_DDL = """
DROP TABLE IF EXISTS pp_stage;
CREATE UNLOGGED TABLE pp_stage (
    transaction_id text, price numeric, date_of_transfer text, postcode text,
    property_type text, old_new text, duration text, paon text, saon text,
    street text, locality text, town_city text, district text, county text,
    ppd_category text, record_status text
);
"""

# One row per physical address. Price Paid identifies an address by postcode plus
# PAON (house number or name) and SAON (flat or unit), so thirty years of sales
# at one dwelling collapse to a single property rather than thirty.
#
# md5 rather than the pipeline's sha1: Postgres ships md5() in core but not
# sha1(), and pgcrypto is not installed here. The key only has to be stable and
# unique per address — it is a deduplication key, not a security primitive.
ADDRESS_KEY = """
    'GB-' || md5(
        upper(coalesce(s.postcode, '')) || '|' ||
        upper(coalesce(s.paon, ''))     || '|' ||
        upper(coalesce(s.saon, ''))
    )
"""

# D/S/T are all houses for this project's app-wide four-way type. The finer build
# form, and tenure and new-build status, are stored per sale in price_paid_attributes
# below. They used to be dropped here, with a comment that the model "learns it from
# price level anyway" — but price is the target, so it can never see that at
# prediction time.
PROPERTY_TYPE_SQL = """
    CASE s.property_type
        WHEN 'D' THEN 'house' WHEN 'S' THEN 'house' WHEN 'T' THEN 'house'
        WHEN 'F' THEN 'apartment' ELSE 'other'
    END
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=CSV_PATH)
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="delete existing land_registry rows first (the address key differs "
        "from the ORM pipeline's, so mixing the two would duplicate addresses)",
    )
    args = parser.parse_args()

    if not args.csv.exists():
        raise SystemExit(f"{args.csv} not found")

    db = SessionLocal()
    # This job legitimately runs for hours — the national Price Paid load took 25.
    # property_cortex carries statement_timeout = 4h as a guard against a runaway
    # analytical query (see scripts/tune_databases.sql); a bulk load is exactly
    # the case that guard is not meant to catch, so it opts out by name rather
    # than the timeout being lowered for everyone.
    db.execute(text("SET statement_timeout = 0"))
    if not db.execute(text("SELECT to_regclass('public.postcode_lookup') IS NOT NULL")).scalar():
        raise SystemExit("postcode_lookup is missing. Run scripts/load_onspd.py first.")

    started = time.time()

    if args.fresh:
        logger.info("clearing existing land_registry rows...")
        db.execute(text("DELETE FROM property_valuations WHERE source LIKE 'land_registry%'"))
        db.execute(
            text(
                """
                DELETE FROM properties p
                WHERE p.country_code = :cc
                  AND NOT EXISTS (SELECT 1 FROM property_valuations v
                                  WHERE v.property_id = p.id)
                """
            ),
            {"cc": COUNTRY_CODE},
        )
        db.commit()
        logger.info("  cleared (%.0fs)", time.time() - started)

    # ---------------------------------------------------------------- stage
    for statement in STAGE_DDL.strip().split(";"):
        if statement.strip():
            db.execute(text(statement))
    db.commit()

    logger.info("COPY %s (%.1f GB)...", args.csv.name, args.csv.stat().st_size / 1e9)
    raw = db.connection().connection.driver_connection
    copied = 0
    with (
        raw.cursor() as cur,
        cur.copy("COPY pp_stage FROM STDIN WITH (FORMAT CSV)") as copy,
        args.csv.open("rb") as handle,
    ):
        while chunk := handle.read(1 << 22):
            copy.write(chunk)
            copied += len(chunk)
    raw.commit()
    staged = db.execute(text("SELECT count(*) FROM pp_stage")).scalar()
    logger.info("  staged %d rows (%.0fs)", staged, time.time() - started)

    # Indexes on the staging table, not the source CSV: the joins below are the
    # expensive part and without these they are repeated sequential scans.
    db.execute(text("CREATE INDEX ON pp_stage (upper(replace(postcode, ' ', '')))"))
    db.execute(text("ANALYZE pp_stage"))
    db.commit()
    logger.info("  staged indexes built (%.0fs)", time.time() - started)

    # ----------------------------------------------------------- properties
    logger.info("inserting properties...")
    inserted_properties = db.execute(
        text(
            f"""
            INSERT INTO properties
                (id, sg_code_21, property_type, latitude, longitude, location,
                 h3_8, h3_9, h3_10, postcode, country_code, location_accuracy,
                 created_at, updated_at)
            SELECT DISTINCT ON (key)
                gen_random_uuid(), key, ptype, pl.latitude, pl.longitude,
                ST_SetSRID(ST_MakePoint(pl.longitude, pl.latitude), 4326),
                h3_lat_lng_to_cell(POINT(pl.longitude, pl.latitude), 8)::text,
                h3_lat_lng_to_cell(POINT(pl.longitude, pl.latitude), 9)::text,
                h3_lat_lng_to_cell(POINT(pl.longitude, pl.latitude), 10)::text,
                s.postcode, :cc, 'postcode_centroid', now(), now()
            FROM (
                SELECT s.*, {ADDRESS_KEY} AS key, {PROPERTY_TYPE_SQL} AS ptype
                FROM pp_stage s
                WHERE s.ppd_category = :cat AND s.price > 0 AND s.postcode <> ''
            ) s
            JOIN postcode_lookup pl
              ON pl.postcode = upper(replace(s.postcode, ' ', ''))
             AND pl.latitude IS NOT NULL
            -- Newest first so an address's stored attributes reflect its latest
            -- sale rather than whichever row the planner happened to emit first.
            ORDER BY key, s.date_of_transfer DESC
            ON CONFLICT (sg_code_21) DO NOTHING
            """
        ),
        {"cc": COUNTRY_CODE, "cat": MARKET_CATEGORY},
    ).rowcount
    db.commit()
    logger.info("  %d new properties (%.0fs)", inserted_properties, time.time() - started)

    # ------------------------------------------------------------ valuations
    logger.info("inserting sales...")
    inserted_sales = db.execute(
        text(
            f"""
            INSERT INTO property_valuations
                (id, property_id, market_value, valuation_date, source, category,
                 created_at)
            SELECT gen_random_uuid(), p.id, s.price,
                   to_date(split_part(s.date_of_transfer, ' ', 1), 'YYYY-MM-DD'),
                   :source, lower(s.district), now()
            FROM (
                SELECT s.*, {ADDRESS_KEY} AS key
                FROM pp_stage s
                WHERE s.ppd_category = :cat AND s.price > 0 AND s.postcode <> ''
            ) s
            JOIN properties p ON p.sg_code_21 = s.key
            ON CONFLICT DO NOTHING
            """
        ),
        {"source": SOURCE_TAG, "cat": MARKET_CATEGORY},
    ).rowcount
    db.commit()
    logger.info("  %d sales (%.0fs)", inserted_sales, time.time() - started)

    logger.info("inserting sale attributes...")
    from backfill_price_paid_attributes import ATTRIBUTES_INSERT

    attributes = db.execute(text(ATTRIBUTES_INSERT)).rowcount
    db.commit()
    logger.info("  %d sale attributes (%.0fs)", attributes, time.time() - started)

    db.execute(text("DROP TABLE IF EXISTS pp_stage"))
    db.execute(text("ANALYZE price_paid_attributes"))
    db.execute(text("ANALYZE properties"))
    db.execute(text("ANALYZE property_valuations"))
    db.commit()

    summary = db.execute(
        text(
            """
            SELECT count(*) AS sales,
                   count(DISTINCT property_id) AS props,
                   count(DISTINCT category) AS districts,
                   min(valuation_date) AS first, max(valuation_date) AS last
            FROM property_valuations WHERE source LIKE 'land_registry%'
            """
        )
    ).one()
    logger.info(
        "DONE in %.0f min: %d sales at %d addresses across %d districts, %s to %s",
        (time.time() - started) / 60,
        summary.sales,
        summary.props,
        summary.districts,
        summary.first,
        summary.last,
    )

    # The dashboard reads a precomputed coverage summary, and a load this size
    # changes every figure in it. build_coverage_summary.py's docstring has
    # always said this loader calls it; until now nothing did, so the summary
    # went stale — or, on a database where it had never been built, stayed absent
    # and the dashboard returned 503 — after every ingest.
    logger.info("rebuilding the coverage summary the dashboard reads...")
    from build_coverage_summary import build as build_coverage_summary

    build_coverage_summary()

    # Likewise the repeat-sales growth index the recommender and appraisal score
    # against: every new sale can form a pair with an earlier one.
    logger.info("rebuilding the growth summary...")
    from build_growth_summary import main as build_growth_summary

    build_growth_summary()


if __name__ == "__main__":
    main()
