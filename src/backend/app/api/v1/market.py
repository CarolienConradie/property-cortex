from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.analytics import EconomicIndicator
from app.infrastructure.db.models.geography import Suburb
from app.infrastructure.db.models.property import Property, PropertySale, RentalListing
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

router = APIRouter()


@router.get("/trends/{suburb_code}")
async def get_market_trends(
    suburb_code: str,
    years: int = Query(5, ge=1, le=20),
    db: Session = Depends(get_db),
):
    sales = (
        db.query(
            func.extract("year", PropertySale.sale_date).label("year"),
            func.avg(PropertySale.sale_price).label("avg_price"),
            func.percentile_cont(0.5).within_group(PropertySale.sale_price).label("median_price"),
            func.count(PropertySale.id).label("sales_count"),
        )
        .join(Property, PropertySale.property_id == Property.id)
        .filter(
            Property.suburb_code == suburb_code,
            PropertySale.sale_date >= func.now() - func.make_interval(years=years),
        )
        .group_by(func.extract("year", PropertySale.sale_date))
        .order_by("year")
        .all()
    )

    rental_stats = (
        db.query(
            func.avg(RentalListing.monthly_rent).label("avg_rent"),
            func.count(RentalListing.id).label("rental_count"),
        )
        .join(Property, RentalListing.property_id == Property.id)
        .filter(
            Property.suburb_code == suburb_code,
            RentalListing.is_active,
        )
        .first()
    )

    market_health = {}
    if len(sales) >= 2:
        first_year = sales[0]
        last_year = sales[-1]
        if first_year.avg_price and last_year.avg_price:
            price_diff = last_year.avg_price - first_year.avg_price
            appreciation = (price_diff / first_year.avg_price) * 100
            market_health["appreciation_rate"] = round(appreciation / len(sales), 2)

    return {
        "suburb_code": suburb_code,
        "yearly_trends": [
            {
                "year": int(s.year),
                "avg_price": float(s.avg_price) if s.avg_price else None,
                "median_price": float(s.median_price) if s.median_price else None,
                "sales_count": int(s.sales_count),
            }
            for s in sales
        ],
        "rental_market": {
            "avg_monthly_rent": float(rental_stats.avg_rent) if rental_stats.avg_rent else None,
            "active_listings": int(rental_stats.rental_count) if rental_stats.rental_count else 0,
        },
        "market_health": market_health,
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
