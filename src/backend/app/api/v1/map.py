from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.amenity import Amenity
from app.infrastructure.db.models.geography import Suburb
from app.infrastructure.db.models.property import Property
from fastapi import APIRouter, Depends, Query
from geoalchemy2 import functions as geo_func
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
    query = db.query(
        Property.id,
        Property.latitude,
        Property.longitude,
        Property.property_type,
        Property.bedrooms,
        Property.bathrooms,
        Property.erf_size_sq_m,
        Property.floor_area_sq_m,
        Property.h3_10,
    ).filter(geo_func.ST_Intersects(Property.location, geo_func.ST_GeomFromText(bbox, 4326)))
    if property_type:
        query = query.filter(Property.property_type == property_type)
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
    db: Session = Depends(get_db),
):
    bbox = f"POLYGON(({sw_lng} {sw_lat}, {ne_lng} {sw_lat}, {ne_lng} {ne_lat}, {sw_lng} {ne_lat}, {sw_lng} {sw_lat}))"
    query = db.query(Amenity).filter(
        geo_func.ST_Intersects(Amenity.location, geo_func.ST_GeomFromText(bbox, 4326))
    )
    if amenity_type:
        query = query.filter(Amenity.amenity_type == amenity_type)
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
                "geometry": s.geojson,
            }
            for s in suburbs
        ],
    }
