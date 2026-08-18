"""
Remove every synthetic row written by scripts/seed.py.

After this runs, every number the application displays comes from a published
municipal source. Anything the seeder invented — properties, sales, rentals,
suburbs, amenities, crime, economics, census — is deleted.

This is destructive and not reversible. Real data is re-ingestible by rerunning
the valuation_roll_* pipelines; synthetic data is regenerable with seed.py.

    PYTHONPATH=src/backend python scripts/purge_synthetic_data.py --dry-run
    PYTHONPATH=src/backend python scripts/purge_synthetic_data.py --yes
"""

import argparse
import logging

from app.infrastructure.db.base import SessionLocal
from sqlalchemy import text

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

REAL_SOURCE_PREFIX = "valuation_roll_"

# Tables the seeder fully owns. None of these has a real-data pipeline that has
# been run against this database, so they are emptied wholesale.
SYNTHETIC_TABLES = [
    "property_sales",
    "rental_listings",
    "for_sale_listings",
    "crime_records",
    "economic_indicators",
    "census_data",
    "public_transport_stops",
    "roads",
    "amenities",
    # Derived per-suburb tables, all built from seeded suburbs.
    "police_station_suburbs",
    "suburb_wind_scores",
    "weather_records",
    "investment_scores",
    "ml_predictions",
]

# Deleted in dependency order after the tables above.
CLEANUP_STEPS = [
    (
        "synthetic valuations",
        f"DELETE FROM property_valuations WHERE source NOT LIKE '{REAL_SOURCE_PREFIX}%'",
    ),
    (
        "properties with no real valuation",
        """
        DELETE FROM properties p
        WHERE NOT EXISTS (
            SELECT 1 FROM property_valuations v
            WHERE v.property_id = p.id AND v.source LIKE 'valuation_roll_%'
        )
        """,
    ),
    # Real properties carry no suburb_code or street_code, so these seeded
    # reference rows are unreferenced once the synthetic properties are gone.
    ("seeded streets", "DELETE FROM streets"),
    ("seeded suburbs", "DELETE FROM suburbs"),
]


def counts(db) -> dict[str, int]:
    out = {}
    for table in [*SYNTHETIC_TABLES, "properties", "property_valuations", "suburbs", "streets"]:
        try:
            out[table] = db.execute(text(f"SELECT count(*) FROM {table}")).scalar()
        except Exception:
            out[table] = -1  # table does not exist in this database
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--yes", action="store_true", help="actually delete")
    parser.add_argument("--dry-run", action="store_true", help="report only")
    args = parser.parse_args()

    db = SessionLocal()
    before = counts(db)

    real = db.execute(
        text("SELECT count(*) FROM property_valuations WHERE source LIKE :p"),
        {"p": f"{REAL_SOURCE_PREFIX}%"},
    ).scalar()
    logger.info("real valuations that will be kept: %s", f"{real:,}")

    if not args.yes or args.dry_run:
        logger.info("\n--dry-run (or missing --yes): nothing deleted. Current counts:")
        for table, n in before.items():
            logger.info("  %-28s %s", table, "MISSING" if n < 0 else f"{n:,}")
        return

    for table in SYNTHETIC_TABLES:
        if before.get(table, -1) < 0:
            continue
        deleted = db.execute(text(f"DELETE FROM {table}")).rowcount
        logger.info("  emptied %-26s %s rows", table, f"{deleted:,}")

    for label, sql in CLEANUP_STEPS:
        deleted = db.execute(text(sql)).rowcount
        logger.info("  deleted %-26s %s rows", label, f"{deleted:,}")

    db.commit()

    after = counts(db)
    logger.info("\nremaining:")
    for table, n in after.items():
        logger.info("  %-28s %s", table, "MISSING" if n < 0 else f"{n:,}")

    leftover = db.execute(
        text("SELECT count(*) FROM property_valuations WHERE source NOT LIKE :p"),
        {"p": f"{REAL_SOURCE_PREFIX}%"},
    ).scalar()
    assert leftover == 0, f"{leftover} non-roll valuations survived"
    logger.info("\nevery remaining valuation comes from a municipal roll")


if __name__ == "__main__":
    main()
