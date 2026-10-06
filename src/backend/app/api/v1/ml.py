import json
import uuid
from functools import lru_cache
from pathlib import Path

from app.infrastructure.db.base import get_db
from app.infrastructure.ml.evaluation.harness import DEFAULT_COUNTRY
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

router = APIRouter()

# Cross-validation takes several minutes, so the endpoint serves an artifact built
# by scripts/generate_evaluation_report.py rather than running it per request.
EVALUATION_REPORT_DIR = Path("data/models")


def _evaluation_path(country: str) -> Path:
    """One report per country, suffixed by its ISO code.

    South Africa used to keep an unsuffixed `evaluation_report.json` because it
    came first. With South Africa gone the exception has nothing to describe, so
    every country now follows the same rule.
    """
    return EVALUATION_REPORT_DIR / f"evaluation_report_{country}.json"


@router.get("/evaluation")
def get_evaluation_report(country: str = Query(DEFAULT_COUNTRY)):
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
    from app.infrastructure.ml.serving.valuation_model import load_property_row

    row = load_property_row(db, property_id)
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "No recorded sale for this property. Only properties with a Price Paid "
                "transaction can be explained by this model."
            ),
        )
    # The administrative-parcel refusal that used to sit here was a South
    # African roll concept: a municipal or public-service erf carries a rating
    # figure rather than a price. Price Paid has no equivalent — the loader
    # already keeps only category A transfers, which are full-market sales by
    # definition — and the check read the district name out of `category`, where
    # a UK row keeps its district. Verified against all 467 districts in the
    # data: none classified as administrative, so it never fired.
    from app.infrastructure.ml.serving.valuation_model import CountryMismatchError

    try:
        return _valuation_model().explain(row)
    except CountryMismatchError as mismatch:
        # 503 rather than 404: the property is valuable and the model is simply
        # not there yet, which is a fact about this deployment rather than about
        # the resource. Returning the other country's model's answer instead
        # would be a confident number in the wrong price regime.
        raise HTTPException(status_code=503, detail=str(mismatch)) from mismatch
