"""
Score the model on a period that had not happened yet.

Every published figure in this project holds out *space* — a neighbourhood under
spatial blocking, a district under cross-district. None holds out *time*, so all
of them describe a model predicting an unseen area in the same period. That is
not the question the application is asked: a buyer wants today's price, and
today is always after the last row the model was fitted on.

Three things are measured, and the second is the one that makes this more than
another row in a table.

1. **Temporal R²** under a rolling origin — train on everything before a year,
   test on that year, five times. The fifth split strategy.

2. **The `sale_year` ablation.** `sale_year` is a model feature, worth 0.3 of R²
   under spatial blocking (it is what rescued the model from losing to a cell
   median). A gradient-boosted tree cannot extrapolate past the range it was
   fitted on, so every test year lands in the leaf for the last year of
   training: asked for 2025 by a model trained to 2024, the trees answer 2024.
   The ablation measures what that costs, and whether the feature that helps
   most in-period hurts out-of-period.

3. **Error by forecast horizon** — train once to a cutoff, then score each
   following year separately. A single temporal score hides the shape of the
   failure; the bias should widen the further ahead it is asked.

    PYTHONPATH=src/backend python scripts/measure_temporal_evaluation.py
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from app.infrastructure.db.base import SessionLocal
from app.infrastructure.ml.evaluation import harness
from app.infrastructure.ml.evaluation.harness import (
    DEFAULT_COUNTRY,
    EVALUATION_REGIONS,
    MAX_TRAINING_ROWS,
    _baseline_predict,
    _fit_predict,
    _score,
    load_evaluation_frame,
)
from app.infrastructure.ml.evaluation.splits import last_complete_year, temporal_splits

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("data/models")


def report_path(country: str) -> Path:
    return OUTPUT_DIR / f"evaluation_report_{country}.json"


def score_temporal(df: pd.DataFrame, n_splits: int, seed: int, last_year: int | None) -> dict:
    """Rolling-origin folds, scoring the model and the cell-median baseline."""
    folds = []
    for train_idx, test_idx in temporal_splits(df, n_splits=n_splits, last_test_year=last_year):
        train, test = df.iloc[train_idx], df.iloc[test_idx]
        test_year = int(test["sale_year"].iloc[0])

        y_true, y_pred = _fit_predict(train, test, leaky=False, seed=seed)
        model = _score(y_true, y_pred)
        baseline = _score(test["log_value"].to_numpy(), _baseline_predict(train, test))

        folds.append(
            {
                "test_year": test_year,
                "train_rows": int(len(train)),
                "test_rows": int(len(test)),
                "trained_through": int(train["sale_year"].max()),
                "model": {k: round(v, 4) for k, v in model.items() if k != "n_test"},
                "baseline_cell_median": {
                    k: round(v, 4) for k, v in baseline.items() if k != "n_test"
                },
                # Signed, in log space: positive means the model predicted high.
                "median_bias": round(float(np.median(y_pred - y_true)), 4),
            }
        )
        logger.info(
            "  %d: R2 %.4f, median error %.1f%%, bias %+.4f",
            test_year,
            model["r2"],
            model["median_ape"] * 100,
            folds[-1]["median_bias"],
        )

    return {
        "folds": folds,
        "r2": round(float(np.mean([f["model"]["r2"] for f in folds])), 4),
        "r2_sd": round(float(np.std([f["model"]["r2"] for f in folds], ddof=1)), 4),
        "median_ape": round(float(np.mean([f["model"]["median_ape"] for f in folds])), 4),
        "baseline_r2": round(float(np.mean([f["baseline_cell_median"]["r2"] for f in folds])), 4),
        "median_bias": round(float(np.mean([f["median_bias"] for f in folds])), 4),
    }


def score_by_horizon(
    df: pd.DataFrame, cutoff: int, seed: int, last_year: int | None = None
) -> list[dict]:
    """
    One model, trained once to `cutoff`, scored on each following year.

    A single temporal number says the model is worse; this says how the failure
    is shaped. On a rising market a model frozen at `cutoff` should under-predict
    by more every year, because `sale_year` cannot move past its training range.
    """
    train = df[df["sale_year"] <= cutoff]
    # The partial final year is excluded here for the same reason it is excluded
    # from the folds: its composition is whatever has been registered so far.
    ahead = df["sale_year"] > cutoff
    if last_year is not None:
        ahead &= df["sale_year"] <= last_year
    rows = []
    for year in sorted(df.loc[ahead, "sale_year"].unique()):
        test = df[df["sale_year"] == year]
        y_true, y_pred = _fit_predict(train, test, leaky=False, seed=seed)
        scored = _score(y_true, y_pred)
        rows.append(
            {
                "year": int(year),
                "years_ahead": int(year - cutoff),
                "n": int(len(test)),
                "r2": round(scored["r2"], 4),
                "median_ape": round(scored["median_ape"], 4),
                "median_bias": round(float(np.median(y_pred - y_true)), 4),
                # What the market did, for comparison: the model is being asked
                # to cover this move with no feature that can express it.
                "median_price_vs_cutoff": round(
                    float(
                        np.exp(
                            np.median(test["log_value"])
                            - np.median(train.loc[train["sale_year"] == cutoff, "log_value"])
                        )
                    ),
                    4,
                ),
            }
        )
        logger.info(
            "  +%d (%d): R2 %.4f, median error %.1f%%, bias %+.4f, market %.3fx",
            rows[-1]["years_ahead"],
            year,
            rows[-1]["r2"],
            rows[-1]["median_ape"] * 100,
            rows[-1]["median_bias"],
            rows[-1]["median_price_vs_cutoff"],
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--country", default=DEFAULT_COUNTRY)
    parser.add_argument("--splits", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-rows", type=int, default=MAX_TRAINING_ROWS)
    parser.add_argument("--regions", nargs="*", default=None)
    parser.add_argument(
        "--horizon-cutoff",
        type=int,
        default=2018,
        help="train once through this year, then score each year after it",
    )
    parser.add_argument("--skip-ablation", action="store_true")
    parser.add_argument("--skip-horizon", action="store_true")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--patch-report", action="store_true")
    args = parser.parse_args()
    country = args.country

    regions = args.regions if args.regions is not None else EVALUATION_REGIONS.get(country)
    db = SessionLocal()
    df = load_evaluation_frame(
        db, country=country, regions=regions, max_rows=args.max_rows, seed=args.seed
    )
    last_year = last_complete_year(df)
    years = sorted(int(y) for y in df["sale_year"].dropna().unique())
    logger.info(
        "%s: %d rows, %d-%d, last complete year %s",
        country,
        len(df),
        years[0],
        years[-1],
        last_year,
    )

    payload: dict = {
        "generated_at": datetime.now(UTC).isoformat(),
        "country": country,
        "rows": int(len(df)),
        "first_year": years[0],
        "last_year": years[-1],
        "last_complete_year": last_year,
        "seed": args.seed,
        "method": "rolling_origin_expanding_window",
    }

    logger.info("1/3 temporal folds")
    payload["temporal"] = score_temporal(df, args.splits, args.seed, last_year)

    if not args.skip_ablation:
        # The feature that rescued the model in-period, removed. `sale_year` is
        # the one feature whose value cannot survive a temporal split, so the
        # question is whether it is still worth carrying.
        logger.info("2/3 sale_year ablation under the temporal split")
        original = list(harness.NUMERIC_FEATURES)
        try:
            harness.NUMERIC_FEATURES = [c for c in original if c != "sale_year"]
            payload["without_sale_year"] = score_temporal(df, args.splits, args.seed, last_year)
        finally:
            harness.NUMERIC_FEATURES = original

    if not args.skip_horizon:
        logger.info("3/3 error by forecast horizon from %d", args.horizon_cutoff)
        payload["by_horizon"] = {
            "cutoff": args.horizon_cutoff,
            "years": score_by_horizon(df, args.horizon_cutoff, args.seed, last_year),
        }

    destination = args.output or OUTPUT_DIR / f"temporal_evaluation_{country}.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload, indent=2))
    logger.info("wrote %s", destination)

    if args.patch_report:
        path = report_path(country)
        if not path.exists():
            raise SystemExit(f"{path} not found; run generate_evaluation_report.py first")
        report = json.loads(path.read_text())
        report["temporal_evaluation"] = payload
        # The fifth row of the headline table, in the same shape as the others
        # so the page and the model card need no special case for it.
        temporal = payload["temporal"]
        rows = [r for r in report["cross_validation"] if r["strategy"] != "temporal"]
        rows.append(
            {
                "index": len(rows),
                "model": "lightgbm",
                "strategy": "temporal",
                "r2": temporal["r2"],
                "r2_sd": temporal["r2_sd"],
                "mae_log": round(
                    float(np.mean([f["model"]["mae_log"] for f in temporal["folds"]])), 4
                ),
                "median_ape": temporal["median_ape"],
                "n_test": int(sum(f["test_rows"] for f in temporal["folds"])),
                "folds": len(temporal["folds"]),
            }
        )
        rows.append(
            {
                "index": len(rows),
                "model": "baseline_cell_median",
                "strategy": "temporal",
                "r2": temporal["baseline_r2"],
                "r2_sd": round(
                    float(
                        np.std([f["baseline_cell_median"]["r2"] for f in temporal["folds"]], ddof=1)
                    ),
                    4,
                ),
                "mae_log": round(
                    float(
                        np.mean([f["baseline_cell_median"]["mae_log"] for f in temporal["folds"]])
                    ),
                    4,
                ),
                "median_ape": round(
                    float(
                        np.mean(
                            [f["baseline_cell_median"]["median_ape"] for f in temporal["folds"]]
                        )
                    ),
                    4,
                ),
                "n_test": int(sum(f["test_rows"] for f in temporal["folds"])),
                "folds": len(temporal["folds"]),
            }
        )
        report["cross_validation"] = rows
        path.write_text(json.dumps(report, indent=2))
        logger.info("patched %s", path)

    print(json.dumps({k: v for k, v in payload["temporal"].items() if k != "folds"}, indent=2))


if __name__ == "__main__":
    main()
