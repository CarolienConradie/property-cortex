import json
import uuid
from functools import lru_cache
from pathlib import Path

from app.infrastructure.db.base import get_db
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

router = APIRouter()

# Cross-validation takes several minutes, so the endpoint serves an artifact built
# by scripts/generate_evaluation_report.py rather than running it per request.
EVALUATION_REPORT_DIR = Path("data/models")


def _evaluation_path(country: str) -> Path:
    """South Africa keeps the original unsuffixed filename; see the generator."""
    name = "evaluation_report.json" if country == "ZA" else f"evaluation_report_{country}.json"
    return EVALUATION_REPORT_DIR / name


@router.get("/evaluation")
def get_evaluation_report(country: str = Query("ZA")):
    """
    Honest model performance: the same model scored under progressively harder splits.

    Deliberately public and deliberately unflattering. Most applications hide their
    evaluation; showing it is the point of this project.
    """
    country = country.upper()
    path = _evaluation_path(country)
    if not path.exists():
        # 404 rather than 503: for a country that has simply not been modelled
        # yet this is a stable fact about the resource, not a transient outage,
        # and the frontend renders it as "no model has been evaluated" instead of
        # retrying.
        raise HTTPException(
            status_code=404,
            detail=(
                f"No evaluation report for {country}. Generate one with: "
                "PYTHONPATH=src/backend python scripts/generate_evaluation_report.py "
                f"--country {country}"
            ),
        )
    return json.loads(path.read_text())


@lru_cache(maxsize=1)
def _load_valuation_model(mtime: float):
    """Cached by file mtime, so retraining is picked up without a restart."""
    from app.infrastructure.ml.serving.valuation_model import ValuationModel

    return ValuationModel.load()


def _valuation_model():
    from app.infrastructure.ml.serving.valuation_model import MODEL_PATH

    if not MODEL_PATH.exists():
        raise HTTPException(
            status_code=503,
            detail=(
                "Valuation model has not been trained. Run: "
                "PYTHONPATH=src/backend python scripts/train_valuation_model.py"
            ),
        )
    return _load_valuation_model(MODEL_PATH.stat().st_mtime)


@router.get("/valuation/{property_id}")
def explain_valuation(
    property_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """
    Predict one property's value, with an interval and a SHAP breakdown.

    Serves the same estimator that ml/evaluation scores, so the application and
    the model card cannot drift apart. Every response carries the model's honest
    spatial-CV metrics, because a point estimate with a median error this large
    should never be displayed on its own.
    """
    from app.infrastructure.ml.evaluation.harness import ADMINISTRATIVE_USE_CLASSES
    from app.infrastructure.ml.evaluation.roll_categories import classify_roll_category
    from app.infrastructure.ml.serving.valuation_model import load_property_row

    row = load_property_row(db, property_id)
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "No real municipal valuation for this property. Only properties "
                "ingested from a valuation roll can be explained by this model."
            ),
        )
    # The model is trained on market property only. An administrative parcel's
    # roll value is not a price, so a prediction for one would be the model
    # guessing outside anything it has seen — refused rather than served.
    use_class, _ = classify_roll_category(row.get("category"))
    if use_class in ADMINISTRATIVE_USE_CLASSES:
        kind = use_class.replace("_", " ")
        article = "an" if kind[0] in "aeiou" else "a"
        raise HTTPException(
            status_code=422,
            detail=(
                f"This is {article} {kind} parcel. Its roll value is an "
                "administrative figure rather than a market price, so the valuation model "
                "is not trained on parcels like it and does not value them."
            ),
        )
    return _valuation_model().explain(row)
