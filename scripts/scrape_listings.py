"""Re-run the for-sale listing scrapers to backfill image_url.

Usage: .venv/bin/python scripts/scrape_listings.py
"""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "backend"))

from app.infrastructure.pipelines.private_property import PrivatePropertyPipeline
from app.infrastructure.pipelines.rawson import RawsonPipeline
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

DATABASE_URL = "postgresql+psycopg://property_cortex:property_cortex@localhost:5432/property_cortex"


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    engine = create_engine(DATABASE_URL)
    with Session(engine) as session:
        for cls in (RawsonPipeline, PrivatePropertyPipeline):
            result = cls(session).run()
            print(result.to_dict(), flush=True)
    print("Scrape complete", flush=True)


if __name__ == "__main__":
    main()
