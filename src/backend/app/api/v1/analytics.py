from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.infrastructure.analytics import analytics
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.auth import User
from app.api.v1.auth.dependencies import require_user

router = APIRouter()


@router.get("/suburb-summary")
async def suburb_summary(
    _: User = Depends(require_user),
):
    df = analytics.get_suburb_summary()
    return {
        "count": len(df),
        "suburbs": df.fillna(0).to_dict(orient="records"),
    }


@router.get("/market-aggregates")
async def market_aggregates(
    _: User = Depends(require_user),
):
    df = analytics.get_market_aggregates()
    return {
        "count": len(df),
        "markets": df.fillna(0).to_dict(orient="records"),
    }


@router.get("/price-distribution")
async def price_distribution(
    suburb_code: str | None = Query(None),
    _: User = Depends(require_user),
):
    df = analytics.get_price_distribution(suburb_code)
    return {
        "count": len(df),
        "sales": df.fillna(0).to_dict(orient="records"),
    }


@router.get("/crime-trends")
async def crime_trends(
    suburb_code: str | None = Query(None),
    _: User = Depends(require_user),
):
    df = analytics.get_crime_trends(suburb_code)
    return {
        "count": len(df),
        "trends": df.fillna(0).to_dict(orient="records"),
    }


@router.get("/top-suburbs")
async def top_suburbs(
    metric: str = Query("avg_sale_price"),
    limit: int = Query(20, ge=1, le=100),
    _: User = Depends(require_user),
):
    df = analytics.get_top_suburbs_by_metric(metric=metric, limit=limit)
    return {
        "metric": metric,
        "limit": limit,
        "suburbs": df.fillna(0).to_dict(orient="records"),
    }


@router.post("/refresh")
async def refresh_analytics(
    _: User = Depends(require_user),
):
    analytics.refresh_feature_store()
    return {"status": "refreshed", "duckdb_path": str(analytics.db_path)}
