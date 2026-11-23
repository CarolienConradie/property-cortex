"""
Measure prediction-interval coverage, before and after conformal calibration.

The served intervals came from two LightGBM quantile models and had no coverage
guarantee behind them. On the published UK evaluation they achieved **64% at a
nominal 80%** — a number the application disclosed in a footnote. This script
measures that baseline again and measures what replaces it, on one frame, so the
comparison is not between a figure computed today and one computed in September.

Three things are reported, and the middle one is the point:

    quantile_regression        the interval the application served
    calibrated_in_sample       conformal applied without regard for space
    calibrated_spatially       conformal calibrated on held-out H3 blocks

The middle row is the mistake worth measuring. Conformal prediction guarantees
coverage only when the calibration rows are exchangeable with the rows being
predicted, and calibration rows drawn from neighbourhoods the model trained on
are not: their residuals are far smaller than an unseen neighbourhood's. Reported
as its own row because "we added conformal prediction" is not a result — where
the calibration rows came from is the result.

Separate from `generate_evaluation_report.py`, which regenerates everything and
takes hours. This writes the interval section alone and, with --patch-report,
merges it into the existing artifact.

    PYTHONPATH=src/backend python scripts/measure_conformal_intervals.py
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from app.infrastructure.db.base import SessionLocal
from app.infrastructure.ml.evaluation.harness import (
    CONFORMAL_GROUP_COLUMN,
    DEFAULT_COUNTRY,
    EVALUATION_REGIONS,
    MAX_TRAINING_ROWS,
    conformal_intervals,
    load_evaluation_frame,
    quantile_intervals,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("data/models")


def report_path(country: str) -> Path:
    """Matches generate_evaluation_report.py and what the API serves."""
    return OUTPUT_DIR / (
        "evaluation_report.json" if country == "ZA" else f"evaluation_report_{country}.json"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--country", default=DEFAULT_COUNTRY)
    parser.add_argument("--splits", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-rows", type=int, default=MAX_TRAINING_ROWS)
    parser.add_argument(
        "--regions",
        nargs="*",
        default=None,
        help="districts to score; defaults to the published evaluation set",
    )
    parser.add_argument(
        "--skip-baseline",
        action="store_true",
        help="skip re-measuring the uncalibrated quantile interval (halves the run)",
    )
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument(
        "--patch-report",
        action="store_true",
        help="merge the result into the country's evaluation artifact",
    )
    args = parser.parse_args()
    country = args.country

    regions = args.regions if args.regions is not None else EVALUATION_REGIONS.get(country)
    db = SessionLocal()
    df = load_evaluation_frame(
        db, country=country, regions=regions, max_rows=args.max_rows, seed=args.seed
    )
    logger.info(
        "%s: %d rows, %d districts, %d H3-8 cells",
        country,
        len(df),
        df["municipality"].nunique(),
        df["h3_8"].nunique(),
    )

    payload: dict = {
        "generated_at": datetime.now(UTC).isoformat(),
        "country": country,
        "rows": int(len(df)),
        "districts": sorted(df["municipality"].astype(str).unique().tolist()),
        "folds": args.splits,
        "seed": args.seed,
    }

    if not args.skip_baseline:
        # The published baseline, measured the published way: quantile models
        # fitted on the whole of each training fold. Re-run rather than quoted so
        # the two halves of the comparison come from one copy of the data.
        logger.info("1/2 uncalibrated quantile intervals (the published baseline)")
        intervals = quantile_intervals(df, n_splits=args.splits, seed=args.seed)
        payload["quantile_regression"] = {
            "nominal": 0.80,
            "empirical": round(float(intervals["covered"].mean()), 4),
            "median_width_ratio": round(float(intervals["width_ratio"].median()), 3),
            "guarantee": "none",
            "trained_on": "the whole of each training fold",
        }
        logger.info("baseline coverage %.4f", payload["quantile_regression"]["empirical"])

    logger.info("2/2 conformalised quantile intervals")
    _, conformal = conformal_intervals(
        df,
        n_splits=args.splits,
        seed=args.seed,
        group_column=CONFORMAL_GROUP_COLUMN.get(country),
    )
    payload["conformal"] = conformal

    destination = args.output or OUTPUT_DIR / f"conformal_intervals_{country}.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload, indent=2))
    logger.info("wrote %s", destination)

    if args.patch_report:
        path = report_path(country)
        if not path.exists():
            raise SystemExit(f"{path} not found; run generate_evaluation_report.py first")
        report = json.loads(path.read_text())
        report["conformal_intervals"] = conformal
        if "quantile_regression" in payload:
            # The baseline as re-measured here, kept beside the one the artifact
            # already carried. If they disagree, the data or the model moved
            # between reports and both numbers are worth seeing.
            report["prediction_intervals"] = {
                **report.get("prediction_intervals", {}),
                "remeasured": payload["quantile_regression"],
                "remeasured_at": payload["generated_at"],
            }
        path.write_text(json.dumps(report, indent=2))
        logger.info("patched %s", path)

    summary = {
        key: {
            "empirical": payload[source][key_in]["empirical"]
            if source == "conformal"
            else payload[source]["empirical"],
            "median_width_ratio": payload[source][key_in]["median_width_ratio"]
            if source == "conformal"
            else payload[source]["median_width_ratio"],
        }
        for key, source, key_in in (
            ("quantile_regression", "quantile_regression", None),
            ("calibrated_in_sample", "conformal", "calibrated_in_sample"),
            ("calibrated_spatially", "conformal", "calibrated_spatially"),
        )
        if source in payload
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
