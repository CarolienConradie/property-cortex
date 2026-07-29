from app.infrastructure.pipelines.osm_import import (
    AMENITY_CATEGORIES,
    OSM_AMENITY_TYPES,
    OSM_ROAD_TYPES,
    _coerce_osm_type,
)


def test_amenity_categories_defined():
    assert len(AMENITY_CATEGORIES) > 0
    assert "school" in AMENITY_CATEGORIES.get("education", [])


def test_osm_amenity_types_defined():
    assert len(OSM_AMENITY_TYPES) > 0
    assert all(isinstance(t, str) for t in OSM_AMENITY_TYPES)


def test_osm_road_types_defined():
    assert len(OSM_ROAD_TYPES) > 0
    assert "residential" in OSM_ROAD_TYPES
    assert "primary" in OSM_ROAD_TYPES
    assert "secondary" in OSM_ROAD_TYPES


def test_coerce_osm_type():
    assert _coerce_osm_type("amenity", {"amenity": "school"}) == "school"
    assert _coerce_osm_type("amenity", {"amenity": "restaurant"}) == "restaurant"
    assert _coerce_osm_type("highway", {"highway": "residential"}) == "residential"
    assert _coerce_osm_type("amenity", {}) is None
