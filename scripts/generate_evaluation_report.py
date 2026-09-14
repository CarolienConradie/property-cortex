"""
Produce the evaluation artifact served by /api/v1/ml/evaluation.

The harness takes several minutes, so the API reads a precomputed JSON file
rather than running cross-validation inside a request. Regenerate after any
change to the model, features, or ingested data:

    PYTHONPATH=src/backend python scripts/generate_evaluation_report.py --country ZA

One artifact per country. The two countries' targets are different quantities — a
municipal valuation and a sale price — so a single shared file would let one
country's accuracy be displayed under the other's name.
"""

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
    ADMINISTRATIVE_USE_CLASSES,
    load_evaluation_frame,
    out_of_fold_predictions,
    quantile_intervals,
    run_evaluation,
)
from sklearn.metrics import r2_score

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("data/models")
N_SPLITS = 5

# The UK is evaluated on a fixed set of sixteen districts, not nationally, for two
# reasons that are both about feasibility rather than choice. Cross-district
# validation holds out one district per fold, and England and Wales have 466: that
# is 466 model fits, repeated for each ablation. And the harness reads the frame
# into memory before sampling it, which for 29.6m sales does not fit. These sixteen
# are the districts the published UK evaluation has always used — urban and rural,
# north and south — so figures stay comparable across regenerations. South Africa's
# four municipalities are evaluated whole.
EVALUATION_REGIONS: dict[str, list[str] | None] = {
    "ZA": None,
    "GB": [
        "birmingham",
        "blackpool",
        "bournemouth, christchurch and poole",
        "bradford",
        "brighton and hove",
        "buckinghamshire",
        "city of kingston upon hull",
        "cornwall",
        "county durham",
        "leeds",
        "liverpool",
        "north yorkshire",
        "sheffield",
        "somerset",
        "wiltshire",
        "york",
    ],
}


def output_path(country: str) -> Path:
    """
    South Africa keeps the unsuffixed filename it has always had, so existing
    links and the legacy /ml/evaluation route continue to resolve.
    """
    return OUTPUT_DIR / (
        "evaluation_report.json" if country == "ZA" else f"evaluation_report_{country}.json"
    )


def _records(frame: pd.DataFrame) -> list[dict]:
    return json.loads(frame.reset_index().to_json(orient="records"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--country", default="ZA", choices=sorted(harness.COUNTRY_SOURCES))
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    country = args.country

    db = SessionLocal()
    regions = EVALUATION_REGIONS.get(country)
    df = load_evaluation_frame(db, country=country, regions=regions)
    logger.info("%s: %d rows across %d regions", country, len(df), df["municipality"].nunique())
    # Every row, administrative parcels included, so the all-parcels figure can
    # be published beside the scoped one rather than quietly replaced by it.
    # UK rows are never administrative, so there scope changes nothing and a second
    # multi-million-row load would only cost memory.
    all_rows = (
        load_evaluation_frame(db, country=country, scope="all", regions=regions)
        if country == "ZA"
        else df
    )
    rows_excluded = len(all_rows) - len(df)

    logger.info("1/5 cross-validation comparison")
    report, _ = run_evaluation(db, n_splits=N_SPLITS, df=df, country=country)
    results = report.to_frame()

    logger.info("2/5 feature-set ablation")
    original = list(harness.NUMERIC_FEATURES)
    ablations = {}
    try:
        for label, feats in (
            ("without_amenities", ["log_erf_size", "latitude", "longitude"]),
            (
                "with_raw_coordinates",
                ["log_erf_size", "latitude", "longitude", *harness.AMENITY_FEATURES],
            ),
        ):
            harness.NUMERIC_FEATURES = feats
            report_ab, _ = run_evaluation(db, n_splits=N_SPLITS, df=df, country=country)
            ablations[label] = (
                report_ab.to_frame().set_index(["model", "strategy"])["r2"].loc["lightgbm"]
            )
    finally:
        harness.NUMERIC_FEATURES = original

    logger.info("3/5 out-of-fold residuals")
    df["pred_log"] = out_of_fold_predictions(df, n_splits=N_SPLITS)
    df["residual"] = df["pred_log"] - df["log_value"]
    df["abs_pct_error"] = np.abs(np.expm1(df["residual"]))
    df["value_decile"] = pd.qcut(df["market_value"], 10, labels=False, duplicates="drop")

    by_type = (
        df.groupby("property_type", observed=True)
        .agg(
            n=("market_value", "size"),
            median_value=("market_value", "median"),
            median_pct_error=("abs_pct_error", "median"),
            median_residual=("residual", "median"),
        )
        .sort_values("n", ascending=False)
        .round(4)
    )
    by_decile = (
        df.groupby("value_decile")
        .agg(
            n=("market_value", "size"),
            lowest=("market_value", "min"),
            highest=("market_value", "max"),
            median_pct_error=("abs_pct_error", "median"),
            median_residual=("residual", "median"),
        )
        .round(4)
    )
    by_accuracy = (
        df.groupby("location_accuracy", observed=True)
        .agg(n=("market_value", "size"), median_pct_error=("abs_pct_error", "median"))
        .round(4)
    )

    # The scope comparison. Three numbers, because two would mislead:
    #   - the all-rows model scored on every parcel (what "scope=all" publishes);
    #   - that same model scored on market rows only — the gap to the first is
    #     pure denominator, no model change at all;
    #   - the market-trained model on those market rows (overall_median_pct_error
    #     above) — the gap to the second is what training without nominal values
    #     actually bought.
    scope = {
        "name": "market",
        "excluded_use_classes": sorted(ADMINISTRATIVE_USE_CLASSES),
        "rows_all": int(len(all_rows)),
        "rows_excluded": int(rows_excluded),
    }
    if rows_excluded:
        logger.info("3b/5 all-parcels comparison (%d administrative rows)", rows_excluded)
        pred_all = out_of_fold_predictions(all_rows, n_splits=N_SPLITS).to_numpy()
        ape_all = np.abs(np.expm1(pred_all - all_rows["log_value"].to_numpy()))
        administrative = all_rows["use_class"].isin(ADMINISTRATIVE_USE_CLASSES).to_numpy()
        y_all = all_rows["log_value"].to_numpy()
        scope["all_rows_model"] = {
            "median_pct_error_all_parcels": round(float(np.median(ape_all)), 4),
            "median_pct_error_market_rows": round(float(np.median(ape_all[~administrative])), 4),
            "median_pct_error_administrative_rows": round(
                float(np.median(ape_all[administrative])), 4
            ),
            # Pooled out-of-fold R². Comparable to market_model_r2_pooled below
            # only on the market rows: administrative parcels widen the target's
            # variance, and R² over a wider target is higher for no better model.
            "r2_pooled_all_parcels": round(float(r2_score(y_all, pred_all)), 4),
            "r2_pooled_market_rows": round(
                float(r2_score(y_all[~administrative], pred_all[~administrative])), 4
            ),
        }
        scope["market_model_r2_pooled"] = round(float(r2_score(df["log_value"], df["pred_log"])), 4)

    logger.info("4/5 quantile prediction intervals")
    intervals = quantile_intervals(df, n_splits=N_SPLITS)
    coverage = {
        "nominal": 0.80,
        "empirical": round(float(intervals["covered"].mean()), 4),
        "median_width_ratio": round(float(intervals["width_ratio"].median()), 3),
    }

    logger.info("5/5 writing artifact")
    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "country": country,
        "dataset": {
            "valuations": int(len(df)),
            "regions_evaluated": regions,
            "municipalities": sorted(df["municipality"].astype(str).unique().tolist()),
            "h3_cells": int(df["h3_8"].nunique()),
            "median_value": float(df["market_value"].median()),
            "min_value": float(df["market_value"].min()),
            "max_value": float(df["market_value"].max()),
        },
        "scope": scope,
        "cross_validation": _records(results.round(4)),
        "feature_ablation": [
            {
                "strategy": strategy,
                "current": round(
                    float(
                        results.set_index(["model", "strategy"]).loc[("lightgbm", strategy), "r2"]
                    ),
                    4,
                ),
                **{
                    label: round(float(series.loc[strategy]), 4)
                    for label, series in ablations.items()
                },
            }
            for strategy in ["random_kfold", "spatial_block", "cross_town"]
        ],
        "residuals": {
            "overall_median_pct_error": round(float(df["abs_pct_error"].median()), 4),
            "by_property_type": _records(by_type),
            "by_value_decile": _records(by_decile),
            "by_geocode_accuracy": _records(by_accuracy),
        },
        "prediction_intervals": coverage,
    }

    destination = args.output or output_path(country)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload, indent=2))
    logger.info("wrote %s", destination)
    print(json.dumps(payload["prediction_intervals"], indent=2))


if __name__ == "__main__":
    main()
