"""
Recover build form, tenure and new-build status for sales already loaded.

    PYTHONPATH=src/backend python scripts/backfill_price_paid_attributes.py [--keep-csv]

The national load (load_price_paid_bulk.py) staged all three but stored none, then
dropped its staging table and the CSV was deleted, so the only route back is the
source file. This stages pp-complete.csv again and matches each record to the sale
it produced.

Sales do not store their Land Registry transaction id, so the match is on what they
do store: the address key (built exactly as the loader builds it), the transfer
date and the price. Two sales of one address on one day at one price are
indistinguishable by those, and are in practice the same transfer recorded twice;
where they occur, every duplicate sale receives the attributes. Records that match
no sale — sales after the national load, or records Land Registry has corrected
since — are counted and ignored.

The staging table is dropped at the end, and the CSV deleted unless --keep-csv.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "backend"))

from app.infrastructure.db.base import SessionLocal  # noqa: E402
from sqlalchemy import text  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

URL = (
    "http://prod.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com/pp-complete.csv"
)
CSV_PATH = Path("data/raw/uk/pp-complete.csv")

# The sale-attribute insert, shared with load_price_paid_bulk.py so a fresh national
# load stores these from the start rather than needing this backfill again. It reads
# a staging table named pp_stage with the Price Paid column layout.
ATTRIBUTES_INSERT = """
    INSERT INTO price_paid_attributes (valuation_id, build_form, tenure, new_build)
    SELECT v.id,
           CASE s.property_type
               WHEN 'D' THEN 'detached' WHEN 'S' THEN 'semi_detached'
               WHEN 'T' THEN 'terraced' WHEN 'F' THEN 'flat' ELSE 'other'
           END,
           CASE s.duration WHEN 'F' THEN 'freehold' WHEN 'L' THEN 'leasehold' ELSE 'unknown' END,
           s.old_new = 'Y'
    FROM pp_stage s
    JOIN properties p
      ON p.sg_code_21 = 'GB-' || md5(
             upper(coalesce(s.postcode, '')) || '|' ||
             upper(coalesce(s.paon, ''))     || '|' ||
             upper(coalesce(s.saon, ''))
         )
    JOIN property_valuations v
      ON v.property_id = p.id
     AND v.valuation_date = to_date(split_part(s.date_of_transfer, ' ', 1), 'YYYY-MM-DD')
     AND v.market_value = s.price
     AND starts_with(v.source, 'land_registry')
    WHERE s.ppd_category = 'A' AND s.price > 0 AND s.postcode <> ''
    ON CONFLICT (valuation_id) DO NOTHING
"""

STAGE_DDL = """
    CREATE UNLOGGED TABLE pp_stage (
        transaction_id text, price numeric, date_of_transfer text, postcode text,
        property_type text, old_new text, duration text, paon text, saon text,
        street text, locality text, town_city text, district text, county text,
        ppd_category text, record_status text
    )
"""


def download() -> None:
    if CSV_PATH.exists():
        logger.info("using existing %s (%.2f GB)", CSV_PATH, CSV_PATH.stat().st_size / 1e9)
        return
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    partial = CSV_PATH.with_suffix(".csv.part")
    logger.info("downloading %s", URL)
    with httpx.stream("GET", URL, timeout=300, follow_redirects=True) as resp:
        resp.raise_for_status()
        with partial.open("wb") as out:
            for chunk in resp.iter_bytes(1 << 22):
                out.write(chunk)
    partial.rename(CSV_PATH)


def backfill(keep_csv: bool) -> None:
    db = SessionLocal()
    db.execute(text("SET statement_timeout = 0"))
    started = time.time()

    db.execute(text("DROP TABLE IF EXISTS pp_stage"))
    db.execute(text(STAGE_DDL))
    db.commit()
    raw = db.connection().connection.driver_connection
    with (
        raw.cursor() as cur,
        cur.copy("COPY pp_stage FROM STDIN WITH (FORMAT CSV)") as copy,
        CSV_PATH.open("rb") as handle,
    ):
        while chunk := handle.read(1 << 22):
            copy.write(chunk)
    raw.commit()
    staged = db.execute(text("SELECT count(*) FROM pp_stage")).scalar()
    logger.info("staged %d records (%.0fs)", staged, time.time() - started)

    db.execute(text("ANALYZE pp_stage"))
    db.commit()
    inserted = db.execute(text(ATTRIBUTES_INSERT)).rowcount
    db.commit()

    sales = db.execute(
        text("SELECT count(*) FROM property_valuations WHERE starts_with(source, 'land_registry')")
    ).scalar()
    stored = db.execute(text("SELECT count(*) FROM price_paid_attributes")).scalar()
    logger.info(
        "inserted %d; %d of %d UK sales (%.2f%%) now carry attributes (%.0fs)",
        inserted,
        stored,
        sales,
        100 * stored / sales,
        time.time() - started,
    )

    db.execute(text("DROP TABLE pp_stage"))
    db.execute(text("ANALYZE price_paid_attributes"))
    db.commit()
    if not keep_csv:
        CSV_PATH.unlink()
        logger.info("deleted %s", CSV_PATH)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-csv", action="store_true")
    args = parser.parse_args()
    download()
    backfill(args.keep_csv)
