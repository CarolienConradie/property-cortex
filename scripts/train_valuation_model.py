"""
Fit and persist the valuation model that the API serves.

The model is fitted on every real valuation, but the metrics stored alongside it
come from spatial cross-validation, not from this fit — a model scored on its own
training data would report a number the model card explicitly disowns.

    PYTHONPATH=src/backend python scripts/train_valuation_model.py
"""

import argparse
import json
import logging
from pathlib import Path

from app.infrastructure.db.base import SessionLocal
from app.infrastructure.ml.evaluation.harness import DEFAULT_COUNTRY
from app.infrastructure.ml.serving.valuation_model import train_and_save

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)


def evaluation_report_path(country: str) -> Path:
    """Matches what the API serves; see app/api/v1/ml.py."""
    return Path("data/models") / f"evaluation_report_{country}.json"


def honest_metrics(country: str) -> dict:
    """Pull the spatial-CV numbers from the evaluation artifact, if it exists."""
    path = evaluation_report_path(country)
    if not path.exists():
        logger.warning(
            "%s not found — the model will be served without its honest metrics. "
            "Run scripts/generate_evaluation_report.py first.",
            path,
        )
        return {}

    report = json.loads(path.read_text())
    row = next(
        r
        for r in report["cross_validation"]
        if r["model"] == "lightgbm" and r["strategy"] == "spatial_block"
    )
    return {
        "strategy": "spatial_block_cv",
        "r2": row["r2"],
        "median_abs_pct_error": report["residuals"]["overall_median_pct_error"],
        "interval_nominal_coverage": report["prediction_intervals"]["nominal"],
        "interval_empirical_coverage": report["prediction_intervals"]["empirical"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--country", default=DEFAULT_COUNTRY)
    args = parser.parse_args()

    db = SessionLocal()
    metrics = honest_metrics(args.country)
    model = train_and_save(db, honest_metrics=metrics, country=args.country)
    logger.info("trained on %d rows", model.n_training_rows)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
