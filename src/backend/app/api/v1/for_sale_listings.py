from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.property import ForSaleListing, Property
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

router = APIRouter()


@router.get("/search")
async def search_listings(
    suburb: str | None = Query(None),
    source: str | None = Query(None),
    min_price: float | None = Query(None),
    max_price: float | None = Query(None),
    min_bedrooms: int | None = Query(None),
    min_bathrooms: int | None = Query(None),
    is_active: bool | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort_by: str = Query("created_at"),
    sort_order: str = Query("desc"),
    db: Session = Depends(get_db),
):
    query = db.query(ForSaleListing, Property.location_accuracy).outerjoin(
        Property, Property.id == ForSaleListing.property_id
    )
    if suburb:
        query = query.filter(ForSaleListing.suburb.ilike(f"%{suburb}%"))
    if source:
        query = query.filter(ForSaleListing.source == source)
    if min_price is not None:
        query = query.filter(ForSaleListing.price >= min_price)
    if max_price is not None:
        query = query.filter(ForSaleListing.price <= max_price)
    if min_bedrooms is not None:
        query = query.filter(ForSaleListing.bedrooms >= min_bedrooms)
    if min_bathrooms is not None:
        query = query.filter(ForSaleListing.bathrooms >= min_bathrooms)
    if is_active is not None:
        query = query.filter(ForSaleListing.is_active == is_active)

    sort_col = getattr(ForSaleListing, sort_by, ForSaleListing.created_at)
    if sort_order == "asc":
        query = query.order_by(sort_col.asc())
    else:
        query = query.order_by(sort_col.desc())

    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    results = []
    for listing, location_accuracy in rows:
        item = {c.name: getattr(listing, c.name) for c in listing.__table__.columns}
        item["location_accuracy"] = location_accuracy
        results.append(item)
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "results": results,
    }


@router.get("/suburbs")
async def list_suburbs(
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ForSaleListing.suburb)
        .filter(ForSaleListing.suburb.isnot(None))
        .distinct()
        .order_by(ForSaleListing.suburb)
        .all()
    )
    return {"suburbs": [r[0] for r in rows if r[0]]}


@router.get("/sources")
async def list_sources(
    db: Session = Depends(get_db),
):
    rows = db.query(ForSaleListing.source).distinct().order_by(ForSaleListing.source).all()
    return {"sources": [r[0] for r in rows if r[0]]}
