"""
Load UK Land Registry Price Paid sales.

    curl -L -o data/raw/uk/pp-2024.csv \\
      http://prod.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com/pp-2024.csv
    PYTHONPATH=src/backend python scripts/load_land_registry.py
"""

import argparse
import logging

from app.infrastructure.db.base import SessionLocal
from app.infrastructure.pipelines.land_registry import HISTORY_CSV, LandRegistryPipeline

logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--history",
        action="store_true",
        help="load the multi-year district extract instead of a single year",
    )
    args = parser.parse_args()

    db = SessionLocal()
    pipeline = LandRegistryPipeline(db, csv_path=HISTORY_CSV if args.history else None)
    loaded = pipeline.load(pipeline.transform(pipeline.extract()))
    print(f"loaded {loaded} UK sales")


if __name__ == "__main__":
    main()
