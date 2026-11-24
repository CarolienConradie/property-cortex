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
from app.infrastructure.ml.serving.valuation_model import (
    calibration_from_report,
    train_and_save,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)


def evaluation_report_path(country: str) -> Path:
    """Matches what the API serves; see app/api/v1/ml.py."""
    return Path("data/models") / f"evaluation_report_{country}.json"


def load_report(country: str) -> dict:
    """The evaluation artifact, or an empty dict if it has not been generated."""
    path = evaluation_report_path(country)
    if not path.exists():
        logger.warning(
            "%s not found — the model will be served without its honest metrics. "
            "Run scripts/generate_evaluation_report.py first.",
            path,
        )
        return {}
    return json.loads(path.read_text())


def honest_metrics(report: dict) -> dict:
    """Pull the spatial-CV numbers from the evaluation artifact, if it exists."""
    if not report:
        return {}

    row = next(
        r
        for r in report["cross_validation"]
        if r["model"] == "lightgbm" and r["strategy"] == "spatial_block"
    )
    metrics = {
        "strategy": "spatial_block_cv",
        "r2": row["r2"],
        "median_abs_pct_error": report["residuals"]["overall_median_pct_error"],
        "interval_nominal_coverage": report["prediction_intervals"]["nominal"],
        "interval_empirical_coverage": report["prediction_intervals"]["empirical"],
    }

    # Where the artifact carries a conformal section, the coverage the served
    # interval actually achieves is the calibrated one, and reporting the
    # uncalibrated 64% beside a calibrated interval would understate it as badly
    # as the reverse overstated it. The held-out per-fold figure is the one
    # quoted, not the pooled correction's coverage on its own calibration rows.
    conformal = report.get("conformal_intervals") or {}
    if conformal.get("calibrated_spatially"):
        metrics |= {
            "interval_method": "conformalised_quantile_regression",
            "interval_empirical_coverage": conformal["calibrated_spatially"]["empirical"],
            "interval_median_width_ratio": conformal["calibrated_spatially"]["median_width_ratio"],
            "interval_uncalibrated_coverage": conformal["raw_quantile"]["empirical"],
            "interval_worst_group": conformal["calibrated_spatially"].get("worst_group"),
            "interval_worst_group_coverage": conformal["calibrated_spatially"].get(
                "worst_group_coverage"
            ),
        }
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--country", default=DEFAULT_COUNTRY)
    args = parser.parse_args()

    db = SessionLocal()
    report = load_report(args.country)
    metrics = honest_metrics(report)
    calibration = calibration_from_report(report)
    if calibration is None:
        logger.warning(
            "no conformal section in the evaluation artifact — the interval will be "
            "served uncalibrated. Run scripts/measure_conformal_intervals.py."
        )
    else:
        logger.info(
            "conformal correction %.4f from %d out-of-fold rows, %d group correction(s)",
            calibration.correction,
            calibration.n,
            len(calibration.group_corrections),
        )
    # The measured drift curve travels with the model, so a served prediction
    # can say how far past its training data it reaches. Absent on a report with
    # no temporal section, and then the response says "unknown" rather than
    # guessing that the model is fresh.
    horizon = ((report.get("temporal_evaluation") or {}).get("by_horizon") or {}).get("years")
    if not horizon:
        logger.warning(
            "no temporal section in the evaluation artifact — the model will not be "
            "able to report its own staleness. Run scripts/measure_temporal_evaluation.py."
        )
    model = train_and_save(
        db,
        honest_metrics=metrics,
        country=args.country,
        calibration=calibration,
        horizon_bias=horizon,
    )
    logger.info("trained on %d rows, data through %s", model.n_training_rows, model.data_through)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
