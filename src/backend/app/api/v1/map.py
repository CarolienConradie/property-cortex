import json

from app.api.v1.valuations import latest_valuation_lateral, region_name
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.amenity import Amenity
from app.infrastructure.db.models.property import Property
from fastapi import APIRouter, Depends, Query
from geoalchemy2 import functions as geo_func
from sqlalchemy import text
from sqlalchemy import true as sa_true
from sqlalchemy.orm import Session

router = APIRouter()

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
def get_municipality_coverage(db: Session = Depends(get_db)):
    """
    The data footprint of each municipality, with its value distribution.

    The polygon is a concave hull of the properties we actually hold — it is the
    area this project covers, NOT an official municipal boundary, and the two are
    not the same thing. Median values differ roughly sevenfold across these four
    towns, which is why municipality is one of the model's strongest features.
    """
    rows = (
        db.execute(
            text(
                """
            SELECT
                replace(v.source, 'valuation_roll_', '') AS municipality,
                count(*) AS properties,
                round(min(v.market_value)) AS min_value,
                round(percentile_cont(0.5) WITHIN GROUP (ORDER BY v.market_value)) AS median_value,
                round(max(v.market_value)) AS max_value,
                max(v.roll_year) AS roll_year,
                round((st_area(st_convexhull(st_collect(p.location))::geography) / 1e6)::numeric)
                    AS area_km2,
                st_y(st_centroid(st_collect(p.location))) AS centre_lat,
                st_x(st_centroid(st_collect(p.location))) AS centre_lng,
                st_asgeojson(
                    st_simplify(
                        st_concavehull(st_collect(p.location), 0.85),
                        0.002
                    )
                ) AS hull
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

    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": json.loads(r["hull"]) if r["hull"] else None,
                "properties": {
                    "municipality": r["municipality"],
                    "properties_count": r["properties"],
                    "min_value": float(r["min_value"]),
                    "median_value": float(r["median_value"]),
                    "max_value": float(r["max_value"]),
                    "roll_year": r["roll_year"],
                    "area_km2": float(r["area_km2"]) if r["area_km2"] else None,
                    "centre": [float(r["centre_lng"]), float(r["centre_lat"])],
                },
            }
            for r in rows
        ],
    }
