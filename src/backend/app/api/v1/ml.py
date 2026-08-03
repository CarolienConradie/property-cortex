import uuid

from app.api.v1.auth.dependencies import require_user
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.analytics import MLPrediction
from app.infrastructure.db.models.auth import User
from app.infrastructure.ml.serving.prediction_service import PredictionService
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

router = APIRouter()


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
