import uuid

from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.property import Property
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

router = APIRouter()


@router.get("/search")
async def search_properties(
    q: str | None = Query(None),
    suburb_code: str | None = Query(None),
    property_type: str | None = Query(None),
    min_price: float | None = Query(None),
    max_price: float | None = Query(None),
    min_bedrooms: int | None = Query(None),
    min_bathrooms: int | None = Query(None),
    min_erf_size: float | None = Query(None),
    has_pool: bool | None = Query(None),
    has_fibre: bool | None = Query(None),
    has_solar: bool | None = Query(None),
    is_estate: bool | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort_by: str = Query("created_at"),
    sort_order: str = Query("desc"),
    db: Session = Depends(get_db),
):
    query = db.query(Property)
    if suburb_code:
        query = query.filter(Property.suburb_code == suburb_code)
    if property_type:
        query = query.filter(Property.property_type == property_type)
    if min_price is not None:
        pass
    if min_bedrooms:
        query = query.filter(Property.bedrooms >= min_bedrooms)
    if min_bathrooms:
        query = query.filter(Property.bathrooms >= min_bathrooms)
    if has_pool is not None:
        query = query.filter(Property.has_pool == has_pool)
    total = query.count()
    properties = query.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "results": properties,
    }


@router.get("/{property_id}")
async def get_property(
    property_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    property = db.query(Property).filter(Property.id == property_id).first()
    if not property:
        return {"error": "Property not found"}, 404
    return property


@router.get("/{property_id}/valuation")
async def get_property_valuation(
    property_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    from app.infrastructure.db.models.property import PropertyValuation

    property = db.query(Property).filter(Property.id == property_id).first()
    if not property:
        return {"error": "Property not found"}, 404
    valuations = (
        db.query(PropertyValuation)
        .filter(PropertyValuation.property_id == property_id)
        .order_by(PropertyValuation.valuation_date.desc())
        .all()
    )
    return {"property_id": property_id, "valuations": valuations}
