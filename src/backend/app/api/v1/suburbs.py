from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.geography import Suburb
from fastapi import APIRouter, Depends, Query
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
    from app.infrastructure.db.models.property import Property, PropertySale
    from sqlalchemy import func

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
