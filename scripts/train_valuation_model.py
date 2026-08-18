"""
Fit and persist the valuation model that the API serves.

The model is fitted on every real valuation, but the metrics stored alongside it
come from spatial cross-validation, not from this fit — a model scored on its own
training data would report a number the model card explicitly disowns.

    PYTHONPATH=src/backend python scripts/train_valuation_model.py
"""

import json
import logging
from pathlib import Path

from app.infrastructure.db.base import SessionLocal
from app.infrastructure.ml.serving.valuation_model import train_and_save

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

EVALUATION_REPORT = Path("data/models/evaluation_report.json")


def honest_metrics() -> dict:
    """Pull the spatial-CV numbers from the evaluation artifact, if it exists."""
    if not EVALUATION_REPORT.exists():
        logger.warning(
            "%s not found — the model will be served without its honest metrics. "
            "Run scripts/generate_evaluation_report.py first.",
            EVALUATION_REPORT,
        )
        return {}

    report = json.loads(EVALUATION_REPORT.read_text())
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
    db = SessionLocal()
    metrics = honest_metrics()
    model = train_and_save(db, honest_metrics=metrics)
    logger.info("trained on %d rows", model.n_training_rows)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
