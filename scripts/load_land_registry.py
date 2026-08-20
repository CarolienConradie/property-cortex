"""
Load UK Land Registry Price Paid sales.

    curl -L -o data/raw/uk/pp-2024.csv \\
      http://prod.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com/pp-2024.csv
    PYTHONPATH=src/backend python scripts/load_land_registry.py

For all of England and Wales, take the complete file and drop the district
filter. Geocoding comes from the local ONSPD table, so run that loader first:

    curl -L -o data/raw/uk/pp-complete.csv \\
      http://prod.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com/pp-complete.csv
    PYTHONPATH=src/backend python scripts/load_onspd.py
    PYTHONPATH=src/backend python scripts/load_land_registry.py --complete --all-districts
"""

import argparse
import logging

from app.infrastructure.db.base import SessionLocal
from app.infrastructure.pipelines.land_registry import (
    COMPLETE_CSV,
    DISTRICTS,
    HISTORY_CSV,
    LandRegistryPipeline,
)

logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--history",
        action="store_true",
        help="load the multi-year district extract instead of a single year",
    )
    parser.add_argument(
        "--complete",
        action="store_true",
        help="load pp-complete.csv (5.5GB, every sale since 1995)",
    )
    parser.add_argument(
        "--all-districts",
        action="store_true",
        help="load every district in the file rather than the named subset",
    )
    args = parser.parse_args()

    csv_path = COMPLETE_CSV if args.complete else HISTORY_CSV if args.history else None
    db = SessionLocal()
    pipeline = LandRegistryPipeline(
        db,
        csv_path=csv_path,
        districts=None if args.all_districts else DISTRICTS,
    )
    loaded = pipeline.load(pipeline.transform(pipeline.extract()))
    print(f"loaded {loaded} UK sales")


if __name__ == "__main__":
    main()
