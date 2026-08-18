import json
import uuid
from functools import lru_cache
from pathlib import Path

from app.api.v1.auth.dependencies import require_user
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.analytics import MLPrediction
from app.infrastructure.db.models.auth import User
from app.infrastructure.ml.serving.prediction_service import PredictionService
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

router = APIRouter()

# Cross-validation takes several minutes, so the endpoint serves an artifact built
# by scripts/generate_evaluation_report.py rather than running it per request.
EVALUATION_REPORT_PATH = Path("data/models/evaluation_report.json")


@router.get("/evaluation")
async def get_evaluation_report():
    """
    Honest model performance: the same model scored under progressively harder splits.

    Deliberately public and deliberately unflattering. Most applications hide their
    evaluation; showing it is the point of this project.
    """
    if not EVALUATION_REPORT_PATH.exists():
        raise HTTPException(
            status_code=503,
            detail=(
                "Evaluation report has not been generated. Run: "
                "PYTHONPATH=src/backend python scripts/generate_evaluation_report.py"
            ),
        )
    return json.loads(EVALUATION_REPORT_PATH.read_text())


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
async def explain_valuation(
    property_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """
    Predict one property's value, with an interval and a SHAP breakdown.

    Serves the same estimator that ml/evaluation scores, so the application and
    the model card cannot drift apart. Every response carries the model's honest
    spatial-CV metrics, because a point estimate with a 71% median error should
    never be displayed on its own.
    """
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
    return _valuation_model().explain(row)


@router.get("/models")
async def list_models(
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    rows = (
        db.query(
            MLPrediction.model_name,
            MLPrediction.model_version,
            MLPrediction.prediction_type,
            func.avg(MLPrediction.confidence_level).label("avg_confidence"),
            func.count(MLPrediction.id).label("prediction_count"),
            func.max(MLPrediction.prediction_date).label("last_run"),
        )
        .group_by(MLPrediction.model_name, MLPrediction.model_version, MLPrediction.prediction_type)
        .order_by(func.max(MLPrediction.prediction_date).desc().nullslast())
        .all()
    )

    return {
        "models": [
            {
                "name": r.model_name,
                "version": r.model_version,
                "type": r.prediction_type,
                "avg_confidence": round(float(r.avg_confidence), 2) if r.avg_confidence else None,
                "prediction_count": r.prediction_count,
                "last_run": r.last_run.isoformat() if r.last_run else None,
            }
            for r in rows
        ],
        "stats": {
            "total_models": len(rows),
            "total_predictions": db.query(func.count(MLPrediction.id)).scalar(),
        },
    }


@router.get("/feature-importance")
async def get_feature_importance(
    limit: int = Query(12, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    """Average the models' real feature importances across all predictions.

    Each prediction stores the ensemble's ``feature_importances_`` (averaged
    across the tree models). We mean them per feature and normalise to a share
    of total importance so the chart reads as "% of what drives the model".
    """
    from collections import defaultdict

    rows = (
        db.query(MLPrediction.feature_importance)
        .filter(MLPrediction.feature_importance.isnot(None))
        .all()
    )

    totals: dict[str, float] = defaultdict(float)
    counts: dict[str, int] = defaultdict(int)
    for (fi,) in rows:
        if not fi:
            continue
        for key, value in fi.items():
            totals[key] += abs(float(value))
            counts[key] += 1

    means = {k: totals[k] / counts[k] for k in totals if counts[k]}
    grand_total = sum(means.values()) or 1.0
    features = sorted(
        ({"feature": k, "importance": round(100 * v / grand_total, 2)} for k, v in means.items()),
        key=lambda x: x["importance"],
        reverse=True,
    )

    return {"features": features[:limit], "based_on_predictions": len(rows)}


@router.get("/shap/{property_id}")
async def get_property_shap(
    property_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    """Per-property SHAP waterfall: how each feature moves the model from its
    base value to this property's predicted value.

    SHAP values are stored per base model as ``{model}_{feature}``; we sum the
    signed contributions per feature. The base (expected) value isn't persisted,
    so we recover it from the additive identity ``prediction = base + Σ(shap)``.
    """
    from collections import defaultdict

    from app.infrastructure.ml.serving.prediction_service import FEATURE_COLUMNS

    # NB: fallback predictions persist shap_values as JSON null, which SQL
    # IS NOT NULL does not exclude — so filter for a truthy dict in Python and
    # take the most recent one.
    rows = (
        db.query(MLPrediction)
        .filter(MLPrediction.property_id == property_id)
        .order_by(MLPrediction.prediction_date.desc())
        .all()
    )
    pred = next((r for r in rows if r.shap_values), None)
    if not pred:
        return {"available": False}

    # Strip the "{model}_" prefix by matching the longest known feature column,
    # summing contributions for the same feature across models.
    cols_by_len = sorted(FEATURE_COLUMNS, key=len, reverse=True)
    contribs: dict[str, float] = defaultdict(float)
    for key, value in pred.shap_values.items():
        feature = next((c for c in cols_by_len if key.endswith("_" + c) or key == c), key)
        contribs[feature] += float(value)

    prediction_value = float(pred.prediction_value)
    total_contrib = sum(contribs.values())
    base_value = (
        pred.shap_base_value
        if pred.shap_base_value is not None
        else prediction_value - total_contrib
    )

    ordered = sorted(contribs.items(), key=lambda kv: abs(kv[1]), reverse=True)
    return {
        "available": True,
        "property_id": str(property_id),
        "model_name": pred.model_name,
        "base_value": round(base_value, 2),
        "prediction_value": round(prediction_value, 2),
        "lower_bound": float(pred.lower_bound) if pred.lower_bound else None,
        "upper_bound": float(pred.upper_bound) if pred.upper_bound else None,
        "confidence_level": pred.confidence_level,
        "contributions": [{"feature": k, "value": round(v, 2)} for k, v in ordered],
    }


@router.get("/predict/{property_id}")
async def predict_property_value(
    property_id: uuid.UUID,
    model_name: str = Query("ensemble_valuation_v1"),
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    service = PredictionService(db)
    prediction = service.predict(property_id=property_id, model_name=model_name)
    return prediction


@router.get("/predict/{property_id}/rental")
async def predict_rental(
    property_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    service = PredictionService(db)
    prediction = service.predict_rental(property_id=property_id)
    return prediction


@router.get("/predict/{property_id}/appreciation")
async def predict_appreciation(
    property_id: uuid.UUID,
    years: int = Query(5, ge=1, le=20),
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    service = PredictionService(db)
    prediction = service.predict_appreciation(property_id=property_id, years=years)
    return prediction


@router.get("/explanations/{prediction_id}")
async def get_prediction_explanation(
    prediction_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    prediction = db.query(MLPrediction).filter(MLPrediction.id == prediction_id).first()
    if not prediction:
        return {"error": "Prediction not found"}, 404
    return {
        "prediction_id": prediction_id,
        "model_name": prediction.model_name,
        "prediction_value": float(prediction.prediction_value),
        "lower_bound": float(prediction.lower_bound) if prediction.lower_bound else None,
        "upper_bound": float(prediction.upper_bound) if prediction.upper_bound else None,
        "confidence_level": prediction.confidence_level,
        "feature_importance": prediction.feature_importance,
        "shap_values": prediction.shap_values,
        "shap_base_value": prediction.shap_base_value,
        "features": prediction.features_json,
    }


@router.get("/similar/{property_id}")
async def find_similar_properties(
    property_id: uuid.UUID,
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    service = PredictionService(db)
    similar = service.find_similar(property_id=property_id, limit=limit)
    return {"property_id": property_id, "similar_properties": similar}
