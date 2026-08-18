import json

from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.amenity import Amenity, PublicTransportStop
from app.infrastructure.db.models.analytics import CrimeRecord
from app.infrastructure.db.models.geography import (
    FireRiskZone,
    FloodZone,
    PoliceStationSuburb,
    Suburb,
)
from app.infrastructure.db.models.property import Property, PropertyValuation
from fastapi import APIRouter, Depends, Query
from geoalchemy2 import functions as geo_func
from sqlalchemy import func, text
from sqlalchemy.orm import Session

router = APIRouter()


@router.get("/properties")
async def get_map_properties(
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
            PropertyValuation.market_value,
            PropertyValuation.source,
        )
        .join(PropertyValuation, PropertyValuation.property_id == Property.id)
        .filter(geo_func.ST_Intersects(Property.location, geo_func.ST_GeomFromText(bbox, 4326)))
    )
    if property_type:
        query = query.filter(Property.property_type == property_type)
    if min_price is not None:
        query = query.filter(PropertyValuation.market_value >= min_price)
    if max_price is not None:
        query = query.filter(PropertyValuation.market_value <= max_price)
    if zoom < 14:
        query = query.limit(5000)
    properties = query.all()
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
                    "municipality": (p.source or "").replace("valuation_roll_", "") or None,
                },
            }
            for p in properties
        ],
    }


@router.get("/amenities")
async def get_map_amenities(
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
    amenities = query.limit(2000).all()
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


@router.get("/transport")
async def get_map_transport(
    sw_lat: float = Query(...),
    sw_lng: float = Query(...),
    ne_lat: float = Query(...),
    ne_lng: float = Query(...),
    stop_type: str | None = Query(None),
    db: Session = Depends(get_db),
):
    bbox = f"POLYGON(({sw_lng} {sw_lat}, {ne_lng} {sw_lat}, {ne_lng} {ne_lat}, {sw_lng} {ne_lat}, {sw_lng} {sw_lat}))"
    query = db.query(PublicTransportStop).filter(
        geo_func.ST_Intersects(PublicTransportStop.location, geo_func.ST_GeomFromText(bbox, 4326))
    )
    if stop_type:
        query = query.filter(PublicTransportStop.stop_type == stop_type)
    stops = query.limit(3000).all()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [float(s.longitude), float(s.latitude)],
                },
                "properties": {
                    "id": str(s.id),
                    "type": s.stop_type,
                    "name": s.name,
                },
            }
            for s in stops
        ],
    }


@router.get("/crime")
async def get_map_crime(
    sw_lat: float = Query(...),
    sw_lng: float = Query(...),
    ne_lat: float = Query(...),
    ne_lng: float = Query(...),
    category: str | None = Query(None),
    year: int | None = Query(None),
    db: Session = Depends(get_db),
):
    bbox = f"POLYGON(({sw_lng} {sw_lat}, {ne_lng} {sw_lat}, {ne_lng} {ne_lat}, {sw_lng} {ne_lat}, {sw_lng} {sw_lat}))"
    if year is None:
        year = db.query(func.max(CrimeRecord.year)).scalar()
    query = (
        db.query(
            Suburb.code,
            Suburb.name,
            func.sum(CrimeRecord.incident_count).label("total"),
            geo_func.ST_AsGeoJSON(Suburb.geometry).label("geojson"),
        )
        .join(PoliceStationSuburb, PoliceStationSuburb.suburb_code == Suburb.code)
        .join(
            CrimeRecord,
            CrimeRecord.police_station == PoliceStationSuburb.police_station,
        )
        .filter(geo_func.ST_Intersects(Suburb.geometry, geo_func.ST_GeomFromText(bbox, 4326)))
        .filter(CrimeRecord.year == year)
        .group_by(Suburb.code, Suburb.name, Suburb.geometry)
    )
    if category:
        query = query.filter(CrimeRecord.crime_category == category)
    rows = query.all()
    return {
        "type": "FeatureCollection",
        "year": year,
        "features": [
            {
                "type": "Feature",
                "geometry": json.loads(row.geojson),
                "properties": {
                    "code": row.code,
                    "name": row.name,
                    "total": int(row.total or 0),
                    "category": category,
                    "year": year,
                },
            }
            for row in rows
        ],
    }


@router.get("/flood")
async def get_map_flood(
    sw_lat: float = Query(...),
    sw_lng: float = Query(...),
    ne_lat: float = Query(...),
    ne_lng: float = Query(...),
    feature_type: str | None = Query(None),
    db: Session = Depends(get_db),
):
    bbox = f"POLYGON(({sw_lng} {sw_lat}, {ne_lng} {sw_lat}, {ne_lng} {ne_lat}, {sw_lng} {ne_lat}, {sw_lng} {sw_lat}))"
    query = db.query(
        FloodZone.feature_type,
        FloodZone.name,
        FloodZone.description,
        FloodZone.catchment,
        geo_func.ST_AsGeoJSON(FloodZone.geometry).label("geojson"),
    ).filter(geo_func.ST_Intersects(FloodZone.geometry, geo_func.ST_GeomFromText(bbox, 4326)))
    if feature_type:
        query = query.filter(FloodZone.feature_type == feature_type)
    zones = query.order_by(FloodZone.feature_type, FloodZone.name).limit(5000).all()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": json.loads(z.geojson),
                "properties": {
                    "type": z.feature_type,
                    "name": z.name,
                    "description": z.description,
                    "catchment": z.catchment,
                },
            }
            for z in zones
        ],
    }


@router.get("/fire")
async def get_map_fire(
    sw_lat: float = Query(...),
    sw_lng: float = Query(...),
    ne_lat: float = Query(...),
    ne_lng: float = Query(...),
    risk_level: str | None = Query(None),
    db: Session = Depends(get_db),
):
    bbox = f"POLYGON(({sw_lng} {sw_lat}, {ne_lng} {sw_lat}, {ne_lng} {ne_lat}, {sw_lng} {ne_lat}, {sw_lng} {sw_lat}))"
    query = db.query(
        FireRiskZone.name,
        FireRiskZone.veg_type,
        FireRiskZone.risk_level,
        geo_func.ST_AsGeoJSON(FireRiskZone.geometry).label("geojson"),
    ).filter(geo_func.ST_Intersects(FireRiskZone.geometry, geo_func.ST_GeomFromText(bbox, 4326)))
    if risk_level:
        query = query.filter(FireRiskZone.risk_level == risk_level)
    zones = query.order_by(FireRiskZone.risk_level).limit(5000).all()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": json.loads(z.geojson),
                "properties": {
                    "name": z.name,
                    "veg_type": z.veg_type,
                    "risk_level": z.risk_level,
                },
            }
            for z in zones
        ],
    }


@router.get("/suburb-boundaries")
async def get_suburb_boundaries(
    sw_lat: float = Query(...),
    sw_lng: float = Query(...),
    ne_lat: float = Query(...),
    ne_lng: float = Query(...),
    db: Session = Depends(get_db),
):
    bbox = f"POLYGON(({sw_lng} {sw_lat}, {ne_lng} {sw_lat}, {ne_lng} {ne_lat}, {sw_lng} {ne_lat}, {sw_lng} {sw_lat}))"
    suburbs = (
        db.query(
            Suburb.code,
            Suburb.name,
            geo_func.ST_AsGeoJSON(Suburb.geometry).label("geojson"),
        )
        .filter(geo_func.ST_Intersects(Suburb.geometry, geo_func.ST_GeomFromText(bbox, 4326)))
        .all()
    )
    return {
        "suburbs": [
            {
                "code": s.code,
                "name": s.name,
                # ST_AsGeoJSON returns a string; parse it so the client receives
                # a real GeoJSON geometry object (matching /crime and /flood).
                "geometry": json.loads(s.geojson) if s.geojson else None,
            }
            for s in suburbs
        ],
    }


@router.get("/coverage")
async def get_municipality_coverage(db: Session = Depends(get_db)):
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
