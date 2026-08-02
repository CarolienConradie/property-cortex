from datetime import date, timedelta

from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.analytics import EconomicIndicator, MLPrediction
from app.infrastructure.db.models.geography import Suburb
from app.infrastructure.db.models.property import (
    ForSaleListing,
    Property,
    PropertySale,
)
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, text
from sqlalchemy.orm import Session

router = APIRouter()


@router.get("/trends")
async def get_market_trends(
    suburb_code: str | None = Query(None),
    years: int = Query(5, ge=1, le=20),
    db: Session = Depends(get_db),
):
    query = db.query(
        func.extract("year", PropertySale.sale_date).label("year"),
        func.avg(PropertySale.sale_price).label("avg_price"),
        func.percentile_cont(0.5).within_group(PropertySale.sale_price).label("median_price"),
        func.count(PropertySale.id).label("sales_count"),
    ).join(Property, PropertySale.property_id == Property.id)

    if suburb_code:
        query = query.filter(Property.suburb_code == suburb_code)

    query = query.filter(PropertySale.sale_date >= func.now() - text(f"interval '{years} years'"))
    sales = query.group_by(func.extract("year", PropertySale.sale_date)).order_by("year").all()

    return {
        "suburb_code": suburb_code or "all",
        "yearly_trends": [
            {
                "year": int(s.year),
                "avg_price": float(s.avg_price) if s.avg_price else None,
                "median_price": float(s.median_price) if s.median_price else None,
                "sales_count": int(s.sales_count),
            }
            for s in sales
        ],
    }


@router.get("/overview")
async def get_market_overview(
    db: Session = Depends(get_db),
):
    indicator_codes = ["REPO", "PRIME", "CPI", "PROP_INDEX", "GDP_GR", "UNEMP", "CONS_CONF"]
    economic = {}
    for code in indicator_codes:
        ind = (
            db.query(EconomicIndicator)
            .filter(EconomicIndicator.indicator_code == code)
            .order_by(EconomicIndicator.date.desc())
            .first()
        )
        if ind:
            economic[code] = {
                "value": float(ind.value),
                "date": ind.date.isoformat(),
            }

    one_year_ago = date.today() - timedelta(days=365)

    sale_stats = db.query(
        func.percentile_cont(0.5).within_group(PropertySale.sale_price).label("median_price"),
        func.avg(PropertySale.sale_price).label("avg_price"),
    ).first()

    recent_sales = (
        db.query(func.count(PropertySale.id))
        .filter(PropertySale.sale_date >= one_year_ago)
        .scalar()
    )

    active_suburb = (
        db.query(
            Suburb.name,
            func.count(PropertySale.id).label("sales_count"),
        )
        .select_from(PropertySale)
        .join(Property, PropertySale.property_id == Property.id)
        .join(Suburb, Suburb.code == Property.suburb_code)
        .filter(PropertySale.sale_date >= one_year_ago)
        .group_by(Suburb.name)
        .order_by(func.count(PropertySale.id).desc())
        .first()
    )

    listing_stats = (
        db.query(
            func.percentile_cont(0.5).within_group(ForSaleListing.price).label("median_price"),
            func.avg(ForSaleListing.price).label("avg_price"),
            func.count(ForSaleListing.id).label("total_listings"),
        )
        .filter(ForSaleListing.is_active)
        .first()
    )

    platform_stats = {
        "total_properties": db.query(func.count(Property.id)).scalar() or 0,
        "total_suburbs": db.query(func.count(Suburb.code)).scalar() or 0,
        "total_sales": db.query(func.count(PropertySale.id)).scalar() or 0,
        "total_predictions": db.query(func.count(MLPrediction.id)).scalar() or 0,
    }

    return {
        "platform_stats": platform_stats,
        "economic_indicators": economic,
        "metro_highlights": {
            "median_sale_price": (
                float(sale_stats.median_price) if sale_stats and sale_stats.median_price else None
            ),
            "avg_sale_price": (
                float(sale_stats.avg_price) if sale_stats and sale_stats.avg_price else None
            ),
            "total_sales_last_year": recent_sales or 0,
            "most_active_suburb": active_suburb.name if active_suburb else None,
            "avg_listing_price": (
                float(listing_stats.avg_price)
                if listing_stats and listing_stats.avg_price
                else None
            ),
        },
    }


@router.get("/economic")
async def get_economic_indicators(
    indicator_code: str | None = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(EconomicIndicator)
    if indicator_code:
        query = query.filter(EconomicIndicator.indicator_code == indicator_code)
    indicators = query.order_by(EconomicIndicator.date.desc()).limit(100).all()
    return {"indicators": indicators}


@router.get("/heatmap")
async def get_market_heatmap(
    metric: str = Query("median_price"),
    province_code: str | None = Query(None),
    db: Session = Depends(get_db),
):
    heatmap_data = (
        db.query(
            Suburb.code,
            Suburb.name,
            func.avg(PropertySale.sale_price).label("value"),
            Suburb.geometry,
        )
        .join(Property, Property.suburb_code == Suburb.code)
        .join(PropertySale, PropertySale.property_id == Property.id)
        .group_by(Suburb.code, Suburb.name, Suburb.geometry)
        .all()
    )

    return {
        "metric": metric,
        "data": [
            {
                "suburb_code": h.code,
                "suburb_name": h.name,
                "value": float(h.value) if h.value else 0,
            }
            for h in heatmap_data
        ],
    }
