"""
Backfill properties.postcode for UK rows.

The UK ingest hashed postcode + house number into the address key without
keeping the postcode itself, so the EPC join (postcode + house number) and
postcode search had nothing to match on. Migration 017 added the column; this
fills it.

No geocoding is involved — the address key is recomputed from the same CSV the
properties were built from, which makes this cheap and exactly reproducible.

    PYTHONPATH=src/backend python scripts/backfill_uk_postcodes.py
"""

import csv
import logging

from app.infrastructure.db.base import SessionLocal
from app.infrastructure.pipelines.land_registry import (
    COLUMNS,
    DISTRICTS,
    HISTORY_CSV,
    MARKET_CATEGORY,
    LandRegistryPipeline,
)
from sqlalchemy import text

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)


def main() -> None:
    if not HISTORY_CSV.exists():
        raise SystemExit(f"{HISTORY_CSV} not found — run scripts/fetch_price_paid_history.py")

    logger.info("reading %s...", HISTORY_CSV)
    by_key: dict[str, str] = {}
    with HISTORY_CSV.open(newline="", encoding="utf-8", errors="replace") as handle:
        for raw in csv.reader(handle):
            if len(raw) < len(COLUMNS) or raw[0] == COLUMNS[0]:
                continue
            record = dict(zip(COLUMNS, raw, strict=False))
            if record["district"] not in DISTRICTS or record["ppd_category"] != MARKET_CATEGORY:
                continue
            postcode = record["postcode"].strip()
            if postcode:
                by_key[LandRegistryPipeline._address_key(record)] = postcode

    logger.info("  %d address keys carry a postcode", len(by_key))

    db = SessionLocal()
    rows = [{"k": k, "p": p} for k, p in by_key.items()]
    for start in range(0, len(rows), 5000):
        db.execute(
            text(
                "UPDATE properties SET postcode = :p "
                "WHERE sg_code_21 = :k AND country_code = 'GB'"
            ),
            rows[start : start + 5000],
        )
        db.commit()
        if start and start % 100_000 == 0:
            logger.info("  %d / %d", start, len(rows))

    total = db.execute(
        text("SELECT count(postcode) FROM properties WHERE country_code = 'GB'")
    ).scalar()
    gb = db.execute(text("SELECT count(*) FROM properties WHERE country_code = 'GB'")).scalar()
    logger.info("postcode set on %d / %d UK properties", total, gb)


if __name__ == "__main__":
    main()
