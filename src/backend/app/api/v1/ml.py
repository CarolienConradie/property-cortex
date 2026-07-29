import uuid
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.auth import User
from app.infrastructure.db.models.analytics import MLPrediction
from app.infrastructure.ml.serving.prediction_service import PredictionService
from app.api.v1.auth.dependencies import require_user

router = APIRouter()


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
