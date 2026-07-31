from datetime import date, timedelta

from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.geography import Suburb
from app.infrastructure.db.models.property import Property, PropertySale
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

router = APIRouter()


@router.get("/search")
async def search_suburbs(
    q: str | None = Query(None),
    municipality_code: str | None = Query(None),
    province_code: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = db.query(Suburb)
    if q:
        query = query.filter(Suburb.name.ilike(f"%{q}%"))
    if municipality_code:
        query = query.filter(Suburb.municipality_code == municipality_code)
    if province_code:
        query = query.filter(Suburb.province_code == province_code)
    total = query.count()
    suburbs = query.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "results": suburbs,
    }


@router.get("/compare")
async def compare_suburbs(
    suburb_codes: str = Query(..., description="Comma-separated suburb codes"),
    db: Session = Depends(get_db),
):
    codes = [c.strip() for c in suburb_codes.split(",") if c.strip()]
    suburbs = db.query(Suburb).filter(Suburb.code.in_(codes)).all()
    if not suburbs:
        return {"error": "No suburbs found"}, 404

    one_year_ago = date.today() - timedelta(days=365)
    results = []
    for s in suburbs:
        sale_stats = (
            db.query(
                func.percentile_cont(0.5)
                .within_group(PropertySale.sale_price)
                .label("median_price"),
                func.count(PropertySale.id).label("total_sales"),
            )
            .select_from(PropertySale)
            .join(Property, PropertySale.property_id == Property.id)
            .filter(
                Property.suburb_code == s.code,
                PropertySale.sale_date >= one_year_ago,
            )
            .first()
        )

        two_years = date.today() - timedelta(days=730)
        old_median = (
            db.query(
                func.percentile_cont(0.5)
                .within_group(PropertySale.sale_price)
                .label("median_price")
            )
            .select_from(PropertySale)
            .join(Property, PropertySale.property_id == Property.id)
            .filter(
                Property.suburb_code == s.code,
                PropertySale.sale_date.between(two_years, one_year_ago),
            )
            .scalar()
        )

        appreciation = None
        if sale_stats and sale_stats.median_price and old_median:
            appreciation = round(
                (float(sale_stats.median_price) - float(old_median)) / float(old_median) * 100, 1
            )

        results.append(
            {
                "code": s.code,
                "name": s.name,
                "population": s.population,
                "avg_income": s.avg_income,
                "crime_index": s.crime_index,
                "walk_score": s.walk_score,
                "transit_score": s.transit_score,
                "median_price": (
                    float(sale_stats.median_price)
                    if sale_stats and sale_stats.median_price
                    else None
                ),
                "total_sales": sale_stats.total_sales if sale_stats else 0,
                "appreciation": appreciation,
            }
        )

    return {"suburbs": results}


@router.get("/{suburb_code}")
async def get_suburb(
    suburb_code: str,
    db: Session = Depends(get_db),
):
    suburb = db.query(Suburb).filter(Suburb.code == suburb_code).first()
    if not suburb:
        return {"error": "Suburb not found"}, 404
    return suburb


@router.get("/{suburb_code}/stats")
async def get_suburb_stats(
    suburb_code: str,
    db: Session = Depends(get_db),
):
    from app.infrastructure.db.models.analytics import CrimeRecord

    suburb = db.query(Suburb).filter(Suburb.code == suburb_code).first()
    if not suburb:
        return {"error": "Suburb not found"}, 404

    property_stats = (
        db.query(
            func.count(Property.id).label("total_properties"),
            func.avg(Property.erf_size_sq_m).label("avg_erf_size"),
            func.avg(Property.floor_area_sq_m).label("avg_floor_area"),
            func.avg(Property.bedrooms).label("avg_bedrooms"),
        )
        .filter(Property.suburb_code == suburb_code)
        .first()
    )

    sales_stats = (
        db.query(
            func.count(PropertySale.id).label("total_sales"),
            func.avg(PropertySale.sale_price).label("avg_sale_price"),
            func.min(PropertySale.sale_price).label("min_sale_price"),
            func.max(PropertySale.sale_price).label("max_sale_price"),
        )
        .filter(
            PropertySale.property_id == Property.id,
            Property.suburb_code == suburb_code,
        )
        .first()
    )

    recent_crimes = (
        db.query(
            CrimeRecord.crime_category,
            func.sum(CrimeRecord.incident_count).label("total"),
        )
        .filter(
            CrimeRecord.suburb_code == suburb_code,
            CrimeRecord.year >= 2024,
        )
        .group_by(CrimeRecord.crime_category)
        .all()
    )

    return {
        "suburb": suburb_code,
        "property_stats": {
            "total_properties": property_stats[0],
            "avg_erf_size": float(property_stats[1]) if property_stats[1] else None,
            "avg_floor_area": float(property_stats[2]) if property_stats[2] else None,
            "avg_bedrooms": float(property_stats[3]) if property_stats[3] else None,
        },
        "sales_stats": {
            "total_sales": sales_stats[0],
            "avg_sale_price": float(sales_stats[1]) if sales_stats[1] else None,
            "min_sale_price": float(sales_stats[2]) if sales_stats[2] else None,
            "max_sale_price": float(sales_stats[3]) if sales_stats[3] else None,
        },
        "crime_stats": {r[0]: int(r[1]) for r in recent_crimes},
    }


@router.get("/{suburb_code}/explore")
async def explore_suburb(
    suburb_code: str,
    db: Session = Depends(get_db),
):
    from app.infrastructure.db.models.analytics import CrimeRecord

    suburb = db.query(Suburb).filter(Suburb.code == suburb_code).first()
    if not suburb:
        return {"error": "Suburb not found"}, 404

    sale_stats = (
        db.query(
            func.percentile_cont(0.5).within_group(PropertySale.sale_price).label("median_price"),
            func.avg(PropertySale.sale_price).label("avg_price"),
            func.count(PropertySale.id).label("total_sales"),
        )
        .select_from(PropertySale)
        .join(Property, PropertySale.property_id == Property.id)
        .filter(Property.suburb_code == suburb_code)
        .first()
    )

    property_counts = (
        db.query(
            func.count(Property.id).label("total"),
            func.avg(Property.bedrooms).label("avg_bedrooms"),
            func.avg(Property.bathrooms).label("avg_bathrooms"),
        )
        .filter(Property.suburb_code == suburb_code)
        .first()
    )

    total_crime = (
        db.query(func.sum(CrimeRecord.incident_count))
        .filter(CrimeRecord.suburb_code == suburb_code, CrimeRecord.year >= 2024)
        .scalar()
    )

    max_crime = (
        db.query(func.sum(CrimeRecord.incident_count))
        .filter(CrimeRecord.year >= 2024)
        .group_by(CrimeRecord.suburb_code)
        .order_by(func.sum(CrimeRecord.incident_count).desc())
        .first()
    )

    crime_score = 0
    if total_crime and max_crime:
        crime_score = max(0, min(100, round((1 - total_crime / max_crime[0]) * 100)))
    elif suburb.crime_index is not None:
        crime_score = max(0, min(100, round(100 - suburb.crime_index)))

    return {
        "suburb": {
            "code": suburb.code,
            "name": suburb.name,
            "population": suburb.population,
            "avg_income": suburb.avg_income,
            "crime_index": suburb.crime_index,
            "walk_score": suburb.walk_score,
            "transit_score": suburb.transit_score,
        },
        "median_price": (
            float(sale_stats.median_price) if sale_stats and sale_stats.median_price else None
        ),
        "avg_price": float(sale_stats.avg_price) if sale_stats and sale_stats.avg_price else None,
        "total_properties": property_counts.total if property_counts else 0,
        "avg_bedrooms": (
            float(property_counts.avg_bedrooms)
            if property_counts and property_counts.avg_bedrooms
            else None
        ),
        "avg_bathrooms": (
            float(property_counts.avg_bathrooms)
            if property_counts and property_counts.avg_bathrooms
            else None
        ),
        "total_sales": sale_stats.total_sales if sale_stats else 0,
        "crime_score": crime_score,
        "scores": {
            "value": 50,
            "growth": 50,
            "safety": crime_score,
            "schools": 50,
            "transport": suburb.transit_score or 50,
            "amenities": 50,
        },
    }
