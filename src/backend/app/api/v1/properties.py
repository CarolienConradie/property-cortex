import uuid

from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.geography import Street, Suburb
from app.infrastructure.db.models.property import Property, PropertyValuation
from fastapi import APIRouter, Depends, Query
from sqlalchemy import String, or_, text
from sqlalchemy.orm import Session

router = APIRouter()


@router.get("/coverage")
async def get_coverage(db: Session = Depends(get_db)):
    """
    What real data this platform actually holds.

    Every figure comes from published municipal valuation rolls. The synthetic
    seed dataset that previously backed these numbers has been purged, so an
    empty section here means the data genuinely does not exist yet rather than
    that a query failed.
    """
    rows = (
        db.execute(
            text(
                """
            SELECT
                replace(v.source, 'valuation_roll_', '') AS municipality,
                count(*) AS properties,
                count(DISTINCT p.h3_8) AS h3_cells,
                min(v.market_value) AS min_value,
                percentile_cont(0.5) WITHIN GROUP (ORDER BY v.market_value) AS median_value,
                max(v.market_value) AS max_value,
                min(v.roll_year) AS roll_year
            FROM properties p
            JOIN property_valuations v ON v.property_id = p.id
            WHERE v.source LIKE 'valuation_roll_%'
            GROUP BY 1
            ORDER BY 2 DESC
            """
            )
        )
        .mappings()
        .all()
    )

    types = (
        db.execute(
            text(
                """
            SELECT p.property_type,
                   count(*) AS n,
                   percentile_cont(0.5) WITHIN GROUP (ORDER BY v.market_value) AS median_value
            FROM properties p
            JOIN property_valuations v ON v.property_id = p.id
            WHERE v.source LIKE 'valuation_roll_%'
            GROUP BY 1 ORDER BY 2 DESC
            """
            )
        )
        .mappings()
        .all()
    )

    return {
        "municipalities": [
            {k: (float(val) if k.endswith("value") else val) for k, val in row.items()}
            for row in rows
        ],
        "property_types": [
            {
                "property_type": r["property_type"],
                "n": r["n"],
                "median_value": float(r["median_value"]),
            }
            for r in types
        ],
        "total_properties": sum(r["properties"] for r in rows),
    }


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
    query = (
        db.query(
            Property,
            Street.name.label("street_name"),
            Suburb.name.label("suburb_name"),
            # Without the roll value and its municipality a search result is just
            # an erf size and a UUID, which tells the reader nothing.
            PropertyValuation.market_value.label("market_value"),
            PropertyValuation.source.label("valuation_source"),
        )
        .outerjoin(Street, Property.street_code == Street.code)
        .outerjoin(Suburb, Property.suburb_code == Suburb.code)
        .outerjoin(PropertyValuation, PropertyValuation.property_id == Property.id)
    )
    if q:
        pattern = f"%{q}%"
        query = query.filter(
            or_(
                Suburb.name.ilike(pattern),
                Street.name.ilike(pattern),
                Property.sg_code_21.ilike(pattern),
                Property.id.cast(String).ilike(pattern),
            )
        )
    if suburb_code:
        query = query.filter(Property.suburb_code == suburb_code)
    if property_type:
        query = query.filter(Property.property_type == property_type)
    if min_erf_size:
        query = query.filter(Property.erf_size_sq_m >= min_erf_size)
    if min_bedrooms:
        query = query.filter(Property.bedrooms >= min_bedrooms)
    if min_bathrooms:
        query = query.filter(Property.bathrooms >= min_bathrooms)
    if has_pool is not None:
        query = query.filter(Property.has_pool == has_pool)
    if has_fibre is not None:
        query = query.filter(Property.has_fibre == has_fibre)
    if has_solar is not None:
        query = query.filter(Property.has_solar == has_solar)
    if is_estate is not None:
        query = query.filter(Property.is_estate == is_estate)

    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    results = []
    for prop, street_name, suburb_name, market_value, valuation_source in rows:
        item = {c.name: getattr(prop, c.name) for c in prop.__table__.columns}
        item["street_name"] = street_name
        item["suburb_name"] = suburb_name
        item["market_value"] = float(market_value) if market_value is not None else None
        item["municipality"] = (valuation_source or "").replace("valuation_roll_", "") or None
        results.append(item)
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "results": results,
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
