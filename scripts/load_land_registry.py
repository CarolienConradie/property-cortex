"""
Load UK Land Registry Price Paid sales.

    curl -L -o data/raw/uk/pp-2024.csv \\
      http://prod.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com/pp-2024.csv
    PYTHONPATH=src/backend python scripts/load_land_registry.py
"""

import logging

from app.infrastructure.db.base import SessionLocal
from app.infrastructure.pipelines.land_registry import LandRegistryPipeline

logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


def main() -> None:
    db = SessionLocal()
    pipeline = LandRegistryPipeline(db)
    loaded = pipeline.load(pipeline.transform(pipeline.extract()))
    print(f"loaded {loaded} UK sales")


if __name__ == "__main__":
    main()
