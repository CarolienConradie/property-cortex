import uuid

from app.api.v1.valuations import latest_valuation_lateral
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.property import Property, PropertyValuation
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import String, asc, desc, func, or_, text
from sqlalchemy import true as sa_true
from sqlalchemy.orm import Session

router = APIRouter()


# The coverage summary is materialised by scripts/build_coverage_summary.py into
# these two tables, rebuilt after each ingest. They are build artifacts, like the
# amenity features, so they have no migration and are absent until the script
# has run once.
COVERAGE_TABLES = ("coverage_by_region", "coverage_by_type")


@router.get("/coverage")
def get_coverage(
    country: str = Query("ZA", description="ISO country code, e.g. ZA or GB"),
    db: Session = Depends(get_db),
):
    """
    What real data this platform actually holds.

    Every figure comes from published municipal valuation rolls and HM Land
    Registry Price Paid. An empty section means the data genuinely does not exist
    yet rather than that a query failed.

    Read from a precomputed summary, not computed per request. The live version
    ran a DISTINCT ON over every valuation to find the latest per property — and
    ran it twice, once per breakdown. At 2.4m sales that was slow; at 29.7m it ran
    for over eight minutes without returning, and because the handler was
    `async def` over a synchronous session, it froze every other request on the
    server while it did, including ones that touch no database at all. The
    dashboard calls this on load. Nothing in the answer changes between ingests,
    so it does not belong in a request.
    """
    country = country.upper()

    missing = [
        table
        for table in COVERAGE_TABLES
        if db.execute(text("SELECT to_regclass(:t)"), {"t": f"public.{table}"}).scalar() is None
    ]
    if missing:
        # Deliberately not a fallback to the live query: that query is the one
        # that hangs, so falling back would reproduce the bug this table fixes.
        raise HTTPException(
            503,
            "The coverage summary has not been built. Build it with: "
            "PYTHONPATH=src/backend python scripts/build_coverage_summary.py",
        )

    rows = (
        db.execute(
            text(
                """
                SELECT municipality, properties, h3_cells, min_value, median_value,
                       max_value, roll_year
                FROM coverage_by_region
                WHERE country_code = :country
                ORDER BY properties DESC
                """
            ),
            {"country": country},
        )
        .mappings()
        .all()
    )
    types = (
        db.execute(
            text(
                """
                SELECT property_type, n, median_value
                FROM coverage_by_type
                WHERE country_code = :country
                ORDER BY n DESC
                """
            ),
            {"country": country},
        )
        .mappings()
        .all()
    )

    return {
        "municipalities": [
            {
                k: (float(val) if k.endswith("value") and val is not None else val)
                for k, val in row.items()
            }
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


# Sort keys a caller may name, mapped to what they sort on. A whitelist because
# the value reaches ORDER BY: anything not in here is rejected rather than
# interpolated. `market_value` sorts on the lateral's column, not the table's.
SORTABLE = {
    "created_at": Property.created_at,
    "market_value": None,  # resolved from the lateral below
    "erf_size_sq_m": Property.erf_size_sq_m,
    "floor_area_sq_m": Property.floor_area_sq_m,
    "bedrooms": Property.bedrooms,
    "year_built": Property.year_built,
}


@router.get("/search")
def search_properties(
    q: str | None = Query(None),
    country: str | None = Query(None, description="ISO country code, e.g. ZA or GB"),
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
    sort_by: str = Query("created_at", description=f"One of: {', '.join(SORTABLE)}"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    latest_valuation = latest_valuation_lateral()
    # Conditions on `properties` alone are collected rather than applied, because
    # the row count below can be answered from that table on its own. Anything
    # touching the joined valuation goes in `price_conditions`, which does force
    # the count to keep the LATERAL.
    property_conditions = []
    price_conditions = []
    if q:
        pattern = f"%{q}%"
        # Postcode, not suburb or street name. The `suburbs` and `streets`
        # tables were never populated, so those two clauses could never match
        # anything — free-text search silently returned nothing but ID prefixes.
        # Postcode is set on 1.46m properties and is what a UK reader would type.
        property_conditions.append(
            or_(
                Property.postcode.ilike(pattern),
                Property.sg_code_21.ilike(pattern),
                Property.id.cast(String).ilike(pattern),
            )
        )
    if country:
        property_conditions.append(Property.country_code == country.upper())
    if property_type:
        property_conditions.append(Property.property_type == property_type)
    if min_erf_size:
        property_conditions.append(Property.erf_size_sq_m >= min_erf_size)
    if min_bedrooms:
        property_conditions.append(Property.bedrooms >= min_bedrooms)
    if min_bathrooms:
        property_conditions.append(Property.bathrooms >= min_bathrooms)
    if has_pool is not None:
        property_conditions.append(Property.has_pool == has_pool)
    if has_fibre is not None:
        property_conditions.append(Property.has_fibre == has_fibre)
    if has_solar is not None:
        property_conditions.append(Property.has_solar == has_solar)
    if is_estate is not None:
        property_conditions.append(Property.is_estate == is_estate)
    # Price filters run against the latest valuation, the same figure the result
    # carries. They were declared, documented in the OpenAPI schema, and never
    # applied — a caller setting a ceiling got the unfiltered set back with
    # nothing to say so.
    if min_price is not None:
        price_conditions.append(latest_valuation.c.market_value >= min_price)
    if max_price is not None:
        price_conditions.append(latest_valuation.c.market_value <= max_price)

    if sort_by not in SORTABLE:
        raise HTTPException(400, f"Cannot sort by '{sort_by}'. Expected one of {sorted(SORTABLE)}.")

    query = (
        db.query(
            Property,
            # Without the roll value and its municipality a search result is just
            # an erf size and a UUID, which tells the reader nothing.
            latest_valuation.c.market_value.label("market_value"),
            latest_valuation.c.source.label("valuation_source"),
            latest_valuation.c.category.label("valuation_category"),
        )
        # LATERAL to the single most recent valuation. A plain join multiplied
        # every property by its number of price observations — a UK address with
        # 24 recorded sales appeared 24 times, and the reported total (748,293)
        # exceeded the number of properties that exist (490,762).
        .outerjoin(latest_valuation, sa_true())
        .filter(*property_conditions, *price_conditions)
    )

    column = latest_valuation.c.market_value if sort_by == "market_value" else SORTABLE[sort_by]
    direction = desc if sort_order == "desc" else asc
    # Property.id breaks ties. Without a total ordering Postgres makes no
    # guarantee about which rows a LIMIT/OFFSET page returns, so paging through
    # 1.46m properties could repeat some and skip others — and these two
    # parameters were accepted and then ignored entirely, so every page was
    # unordered.
    query = query.order_by(direction(column).nullslast(), Property.id)

    # `query.count()` wraps the whole statement — LATERAL included — in a
    # SELECT count(*) FROM (...), so Postgres ran the correlated subquery once
    # per property just to produce this number. Against 15.8m rows that is not a
    # slow query, it is a different query:
    #
    #   Aggregate  (actual time=171999.794..171999.796 rows=1 loops=1)
    #     ->  Limit  (actual time=0.008..0.008 rows=1 loops=15797742)
    #   Execution Time: 171999.909 ms
    #
    # Nothing about the count depends on the join unless a price bound filters on
    # it, and counting `properties` alone answers the same question in 435ms.
    if price_conditions:
        total = query.count()
    else:
        total = db.query(func.count(Property.id)).filter(*property_conditions).scalar() or 0
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    results = []
    for (
        prop,
        market_value,
        valuation_source,
        valuation_category,
    ) in rows:
        item = {c.name: getattr(prop, c.name) for c in prop.__table__.columns}
        item["market_value"] = float(market_value) if market_value is not None else None
        # Region lives in a different place per country: South African rows use
        # one source per municipality, UK rows all share a Price Paid vintage and
        # carry their district in the valuation category instead.
        source = valuation_source or ""
        if source.startswith("valuation_roll_"):
            item["municipality"] = source.replace("valuation_roll_", "") or None
        else:
            item["municipality"] = (valuation_category or "").lower() or None
        results.append(item)
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "results": results,
    }


@router.get("/{property_id}")
def get_property(
    property_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    property = db.query(Property).filter(Property.id == property_id).first()
    if not property:
        raise HTTPException(404, "Property not found")
    return property


@router.get("/{property_id}/valuation")
def get_property_valuation(
    property_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    property = db.query(Property).filter(Property.id == property_id).first()
    if not property:
        raise HTTPException(404, "Property not found")
    valuations = (
        db.query(PropertyValuation)
        .filter(PropertyValuation.property_id == property_id)
        .order_by(PropertyValuation.valuation_date.desc())
        .all()
    )
    return {"property_id": property_id, "valuations": valuations}
