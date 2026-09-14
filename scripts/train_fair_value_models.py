"""
Fit the fair-value models the recommender prices candidates with.

One bundle per country, each five models fitted on property-grouped folds — see
src/backend/app/infrastructure/ml/serving/fair_value.py for why.

South Africa trains on the whole market-scope roll. The UK trains on sales inside
the recommender's recency window, because those are the only sales it prices; a
model fitted on thirty years of nominal prices would spend its capacity on 1990s
Leeds. The window is sampled down to MAX_TRAINING_ROWS like every other UK frame.

    PYTHONPATH=src/backend python scripts/train_fair_value_models.py            # both
    PYTHONPATH=src/backend python scripts/train_fair_value_models.py --country GB
"""

import argparse
import json
import logging
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "backend"))

from app.api.v1.recommender import MAX_PRICE_AGE_YEARS  # noqa: E402
from app.infrastructure.db.base import SessionLocal  # noqa: E402
from app.infrastructure.ml.evaluation.harness import (  # noqa: E402
    COUNTRY_SOURCES,
    load_evaluation_frame,
)
from app.infrastructure.ml.serving.fair_value import FairValueModel  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)


def recency_start(country: str, today: date) -> date | None:
    years = MAX_PRICE_AGE_YEARS.get(country)
    if years is None:
        return None
    try:
        return today.replace(year=today.year - years)
    except ValueError:  # 29 February
        return today.replace(year=today.year - years, day=28)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--country", choices=sorted(COUNTRY_SOURCES), action="append")
    args = parser.parse_args()

    db = SessionLocal()
    for country in args.country or sorted(COUNTRY_SOURCES):
        started = time.time()
        since = recency_start(country, date.today())
        df = load_evaluation_frame(db, country=country, since=since)
        model = FairValueModel.fit(df, country=country, since=since)
        model.save()
        logger.info("%s done in %.0f min", country, (time.time() - started) / 60)
        print(
            json.dumps(
                {
                    "country": country,
                    "rows": model.n_training_rows,
                    "sales_since": model.trained_on_sales_since,
                    "held_out": model.held_out_metrics,
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
