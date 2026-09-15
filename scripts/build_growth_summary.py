"""
Materialise the repeat-sales growth index the recommender and appraisal read.

It pairs consecutive sales at every address — a window pass over all 29.6m UK
sales, several minutes — and keeps the median annual growth per region. See
src/backend/app/infrastructure/ml/growth.py for the method and why it is not
computed per request.

    PYTHONPATH=src/backend python scripts/build_growth_summary.py

Run it after any ingest. `load_price_paid_bulk.py` calls it automatically.
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "backend"))

from app.infrastructure.db.base import SessionLocal  # noqa: E402
from app.infrastructure.ml.growth import build_growth_summary  # noqa: E402
from sqlalchemy import text  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)


def main() -> None:
    db = SessionLocal()
    # A full pass over every sale is exactly what the 4h guard is not meant to catch.
    db.execute(text("SET statement_timeout = 0"))
    started = time.time()
    build_growth_summary(db)
    db.commit()

    for row in db.execute(
        text(
            """
            SELECT c.country_code, c.repeat_sales, c.pairs, count(r.region) AS regions,
                   percentile_cont(0.5) WITHIN GROUP (ORDER BY r.median_annual_growth) AS typical
            FROM growth_by_country c
            LEFT JOIN growth_by_region r ON r.country_code = c.country_code
            GROUP BY 1, 2, 3 ORDER BY 1
            """
        )
    ):
        logger.info(
            "  %s: %d repeat sales, %d usable pairs, %d regions, median regional growth %s",
            row.country_code,
            row.repeat_sales,
            row.pairs,
            row.regions,
            f"{row.typical:.2%}" if row.typical is not None else "n/a",
        )
    logger.info("done in %.0fs", time.time() - started)


if __name__ == "__main__":
    main()
