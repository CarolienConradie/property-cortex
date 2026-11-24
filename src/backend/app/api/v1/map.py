import json

from app.api.v1.valuations import latest_valuation_lateral, region_name
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.amenity import Amenity
from app.infrastructure.db.models.property import Property
from app.infrastructure.ml.evaluation.harness import DEFAULT_COUNTRY
from fastapi import APIRouter, Depends, Query
from geoalchemy2 import functions as geo_func
from sqlalchemy import text
from sqlalchemy import true as sa_true
from sqlalchemy.orm import Session

router = APIRouter()


def _as_float(value) -> float | None:
    """A region with no rows for a column serves null rather than a 0.0."""
    return float(value) if value is not None else None


def _centre(row) -> list[float] | None:
    """Both halves of a centroid or neither, so the client never gets half a point."""
    if row["centre_lat"] is None or row["centre_lng"] is None:
        return None
    return [float(row["centre_lng"]), float(row["centre_lat"])]


# Zoomed out, points are decorative and 5,000 is plenty. Zoomed in, a viewport
# covers a neighbourhood rather than a country, so a higher cap still bounds the
# response.
MAX_MAP_FEATURES = 5000
MAX_MAP_FEATURES_DETAILED = 20000
MAX_AMENITY_FEATURES = 2000


@router.get("/properties")
def get_map_properties(
    sw_lat: float = Query(...),
    sw_lng: float = Query(...),
    ne_lat: float = Query(...),
    ne_lng: float = Query(...),
    zoom: int = Query(12, ge=1, le=20),
    property_type: str | None = Query(None),
    min_price: float | None = Query(None),
    max_price: float | None = Query(None),
    db: Session = Depends(get_db),
):
    bbox = f"POLYGON(({sw_lng} {sw_lat}, {ne_lng} {sw_lat}, {ne_lng} {ne_lat}, {sw_lng} {ne_lat}, {sw_lng} {sw_lat}))"
    latest = latest_valuation_lateral()
    # The roll value and its municipality are what make a point meaningful — a
    # bare erf size tells the reader nothing about what they are looking at.
    query = (
        db.query(
            Property.id,
            Property.latitude,
            Property.longitude,
            Property.property_type,
            Property.bedrooms,
            Property.bathrooms,
            Property.erf_size_sq_m,
            Property.floor_area_sq_m,
            Property.h3_10,
            Property.location_accuracy,
            latest.c.market_value.label("market_value"),
            latest.c.source.label("source"),
            latest.c.category.label("category"),
        )
        .outerjoin(latest, sa_true())
        .filter(geo_func.ST_Intersects(Property.location, geo_func.ST_GeomFromText(bbox, 4326)))
    )
    if property_type:
        query = query.filter(Property.property_type == property_type)
    if min_price is not None:
        query = query.filter(latest.c.market_value >= min_price)
    if max_price is not None:
        query = query.filter(latest.c.market_value <= max_price)
    # Capped at every zoom, not only below 14. Above it the query was unbounded,
    # so one request with a country-sized bounding box would stream the whole
    # table into memory and serialise it to GeoJSON.
    properties = query.limit(MAX_MAP_FEATURES if zoom < 14 else MAX_MAP_FEATURES_DETAILED).all()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [float(p.longitude), float(p.latitude)],
                },
                "properties": {
                    "id": str(p.id),
                    "type": p.property_type,
                    "bedrooms": p.bedrooms,
                    "bathrooms": p.bathrooms,
                    "erf_size": float(p.erf_size_sq_m) if p.erf_size_sq_m else None,
                    "floor_area": float(p.floor_area_sq_m) if p.floor_area_sq_m else None,
                    "h3": p.h3_10,
                    "location_accuracy": p.location_accuracy,
                    "market_value": float(p.market_value) if p.market_value else None,
                    "municipality": region_name(p.source, p.category),
                },
            }
            for p in properties
        ],
    }


@router.get("/amenities")
def get_map_amenities(
    sw_lat: float = Query(...),
    sw_lng: float = Query(...),
    ne_lat: float = Query(...),
    ne_lng: float = Query(...),
    amenity_type: str | None = Query(None),
    category: str | None = Query(None),
    db: Session = Depends(get_db),
):
    bbox = f"POLYGON(({sw_lng} {sw_lat}, {ne_lng} {sw_lat}, {ne_lng} {ne_lat}, {sw_lng} {ne_lat}, {sw_lng} {sw_lat}))"
    query = db.query(Amenity).filter(
        geo_func.ST_Intersects(Amenity.location, geo_func.ST_GeomFromText(bbox, 4326))
    )
    if amenity_type:
        query = query.filter(Amenity.amenity_type == amenity_type)
    if category:
        query = query.filter(Amenity.category == category)
    amenities = query.limit(MAX_AMENITY_FEATURES).all()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [float(a.longitude), float(a.latitude)],
                },
                "properties": {
                    "id": str(a.id),
                    "type": a.amenity_type,
                    "name": a.name,
                    "category": a.category,
                },
            }
            for a in amenities
        ],
    }


@router.get("/coverage")
def get_municipality_coverage(
    country: str = Query(DEFAULT_COUNTRY),
    db: Session = Depends(get_db),
):
    """
    The data footprint of each region, with its value distribution.

    The polygon is a concave hull of the properties actually held — the area
    this project covers, NOT an official administrative boundary, and the two
    are not the same thing. Median values differ several-fold across regions,
    which is why region is one of the model's strongest features.

    Read from `coverage_by_region`, built by scripts/build_coverage_summary.py.
    This used to run its own query, filtered to `valuation_roll_%` with the
    region read by stripping that prefix off the valuation source — South
    Africa's provenance scheme. It therefore answered every request, including
    the UK ones the only caller makes, with the four Western Cape
    municipalities, and the evaluation page captioned them "4 districts in
    United Kingdom". It is the same defect fixed in /map/properties, in the
    endpoint next to it, left behind because nothing tested this one.

    Computing the hulls per request is also not an option at UK scale: 22
    seconds over 15.7m properties against a fraction of a second over South
    Africa's 96,395. They are built once per ingest instead, like the
    repeat-sales index, because nothing in the answer changes between loads.

    `country=ZA` still answers, because the roll data is still in the database,
    but its regions are rates categories ("residential", "resimp") rather than
    municipalities: the coverage build reads the region from `category` for
    every country, and a South African row keeps its rates category there while
    a UK row keeps its district. That is a leftover of the narrowing to England
    and Wales rather than a feature, and it is stated here rather than left for
    someone to discover in the response.
    """
    country = country.upper()
    rows = (
        db.execute(
            text(
                """
            SELECT municipality, properties, min_value, median_value, max_value,
                   roll_year, area_km2, centre_lat, centre_lng, hull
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

    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": json.loads(r["hull"]) if r["hull"] else None,
                "properties": {
                    "municipality": r["municipality"],
                    "properties_count": r["properties"],
                    "min_value": _as_float(r["min_value"]),
                    "median_value": _as_float(r["median_value"]),
                    "max_value": _as_float(r["max_value"]),
                    "roll_year": r["roll_year"],
                    "area_km2": _as_float(r["area_km2"]),
                    "centre": _centre(r),
                },
            }
            for r in rows
        ],
    }
