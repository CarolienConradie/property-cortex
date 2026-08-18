"""
Download HM Land Registry Price Paid history and filter it to our districts.

Price growth is the one thing South African open data can never provide — we
hold a single roll year per municipality, so there is no time series at all. The
UK publishes every residential sale since 1995, which makes real per-area
appreciation measurable.

The full national file is ~4.5 GB. This fetches one year at a time, keeps only
the rows for the districts we model, and deletes the download before moving on,
so peak disk stays around 200 MB regardless of how many years are requested.

    PYTHONPATH=src/backend python scripts/fetch_price_paid_history.py
    PYTHONPATH=src/backend python scripts/fetch_price_paid_history.py --from 2010
"""

import argparse
import csv
import logging
from pathlib import Path

import httpx
from app.infrastructure.pipelines.land_registry import COLUMNS, DISTRICTS, MARKET_CATEGORY

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

BASE_URL = "http://prod.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com"
OUTPUT = Path("data/raw/uk/pp-history-districts.csv")
TEMP = Path("data/raw/uk/.pp-year.csv")


def fetch_year(year: int) -> Path | None:
    url = f"{BASE_URL}/pp-{year}.csv"
    TEMP.parent.mkdir(parents=True, exist_ok=True)
    try:
        with httpx.stream("GET", url, timeout=900.0, follow_redirects=True) as response:
            if response.status_code != 200:
                logger.warning("  %d: HTTP %d, skipping", year, response.status_code)
                return None
            with TEMP.open("wb") as handle:
                for chunk in response.iter_bytes(chunk_size=1 << 20):
                    handle.write(chunk)
        return TEMP
    except Exception as exc:
        logger.warning("  %d failed: %s", year, str(exc)[:80])
        return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--from", dest="start", type=int, default=1995)
    parser.add_argument("--to", dest="end", type=int, default=2024)
    args = parser.parse_args()

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    kept_total = 0

    with OUTPUT.open("w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow(COLUMNS)

        for year in range(args.start, args.end + 1):
            logger.info("%d ...", year)
            path = fetch_year(year)
            if not path:
                continue

            kept = 0
            with path.open(newline="", encoding="utf-8", errors="replace") as handle:
                for row in csv.reader(handle):
                    if len(row) < len(COLUMNS):
                        continue
                    # Column 12 is district, 14 is the PPD category. Filtering
                    # here rather than at load time keeps the retained file small.
                    if row[12] not in DISTRICTS or row[14] != MARKET_CATEGORY:
                        continue
                    writer.writerow(row[: len(COLUMNS)])
                    kept += 1

            kept_total += kept
            logger.info("  kept %d rows (running total %d)", kept, kept_total)
            path.unlink(missing_ok=True)

    size_mb = OUTPUT.stat().st_size / 1e6
    logger.info("\nwrote %s — %d rows, %.0f MB", OUTPUT, kept_total, size_mb)


if __name__ == "__main__":
    main()
