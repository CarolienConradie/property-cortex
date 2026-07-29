from app.api.v1 import (
    admin,
    analytics,
    assistant,
    data_quality,
    investment,
    map,
    market,
    ml,
    properties,
    suburbs,
)
from app.api.v1.auth.router import router as auth_router
from fastapi import APIRouter

router = APIRouter()

router.include_router(auth_router, prefix="/auth", tags=["Authentication"])
router.include_router(properties.router, prefix="/properties", tags=["Properties"])
router.include_router(suburbs.router, prefix="/suburbs", tags=["Suburbs"])
router.include_router(map.router, prefix="/map", tags=["Map"])
router.include_router(market.router, prefix="/market", tags=["Market"])
router.include_router(ml.router, prefix="/ml", tags=["Machine Learning"])
router.include_router(investment.router, prefix="/investment", tags=["Investment"])
router.include_router(admin.router, prefix="/admin", tags=["Admin"])
router.include_router(assistant.router, prefix="/assistant", tags=["AI Assistant"])
router.include_router(analytics.router, prefix="/analytics", tags=["Analytics"])
router.include_router(data_quality.router, prefix="/data-quality", tags=["Data Quality"])
