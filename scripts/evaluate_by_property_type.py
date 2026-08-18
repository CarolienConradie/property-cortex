"""
Score the model separately for each property class.

One model across houses, farms, commercial and vacant land fits an average of
relationships that have little to do with each other. This runs the same harness
per class and prints them side by side, so the decision to split is made on
measured error rather than on intuition.

    PYTHONPATH=src/backend python scripts/evaluate_by_property_type.py
    PYTHONPATH=src/backend python scripts/evaluate_by_property_type.py --country GB
"""

import argparse
import json
import logging
from pathlib import Path

import pandas as pd
from app.infrastructure.db.base import SessionLocal
from app.infrastructure.ml.evaluation.harness import (
    load_evaluation_frame,
    run_evaluation,
    split_by_property_class,
)

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

OUTPUT = Path("data/models/evaluation_by_property_type.json")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--country", default="ZA")
    parser.add_argument("--splits", type=int, default=5)
    args = parser.parse_args()

    db = SessionLocal()
    full = load_evaluation_frame(db, country=args.country)
    classes = split_by_property_class(full)

    rows = []

    combined, _ = run_evaluation(db, n_splits=args.splits, df=full, country=args.country)
    for record in combined.to_frame().to_dict("records"):
        if record["model"] == "lightgbm":
            rows.append({"property_class": "ALL (one model)", "n": len(full), **record})

    for name, subset in classes.items():
        logger.info("evaluating %s (%d rows)...", name, len(subset))
        try:
            report, _ = run_evaluation(db, n_splits=args.splits, df=subset, country=args.country)
        except ValueError as exc:
            logger.warning("  skipped: %s", exc)
            continue
        for record in report.to_frame().to_dict("records"):
            if record["model"] == "lightgbm":
                rows.append({"property_class": name, "n": len(subset), **record})

    table = pd.DataFrame(rows)
    pivot = table.pivot_table(
        index=["property_class", "n"], columns="strategy", values=["r2", "median_ape"]
    ).round(3)
    print("\n" + "=" * 78)
    print(f"{args.country}: one model vs one model per property class")
    print("=" * 78)
    print(pivot.to_string())

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({"country": args.country, "results": rows}, indent=2, default=str))
    logger.info("\nwrote %s", OUTPUT)


if __name__ == "__main__":
    main()
