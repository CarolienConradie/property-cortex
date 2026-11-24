"""What the map endpoint says about each point it draws."""

import uuid
from datetime import date
from decimal import Decimal

from app.infrastructure.db.models.property import Property, PropertyValuation


def _sale(db_session, *, country: str, lon: str, lat: str, source: str, category: str):
    prop = Property(
        id=uuid.uuid4(),
        sg_code_21=f"MAP-{uuid.uuid4().hex[:16]}",
        country_code=country,
        property_type="house",
        latitude=Decimal(lat),
        longitude=Decimal(lon),
        location=f"SRID=4326;POINT({lon} {lat})",
        erf_size_sq_m=Decimal("300.00"),
    )
    db_session.add(prop)
    db_session.flush()
    db_session.add(
        PropertyValuation(
            property_id=prop.id,
            valuation_date=date(2024, 6, 1),
            market_value=Decimal("250000"),
            source=source,
            category=category,
        )
    )
    db_session.commit()
    return prop


def _feature(client, prop, lon: str, lat: str) -> dict:
    """The properties of `prop`'s feature, from a small box drawn around it."""
    x, y = float(lon), float(lat)
    response = client.get(
        "/api/v1/map/properties",
        params={"sw_lat": y - 0.01, "sw_lng": x - 0.01, "ne_lat": y + 0.01, "ne_lng": x + 0.01},
    )
    assert response.status_code == 200, response.text
    features = response.json()["features"]
    return next(f["properties"] for f in features if f["properties"]["id"] == str(prop.id))


def test_a_uk_point_names_its_district_not_its_data_source(client, db_session):
    """
    The municipality was read by stripping South Africa's `valuation_roll_`
    prefix off the source. UK sales carry `land_registry_complete` and keep
    their district in `category`, so every UK point on the map answered:

        "municipality": "land_registry_complete"
    """
    prop = _sale(
        db_session,
        country="GB",
        lon="-1.8904",
        lat="52.4862",
        source="land_registry_complete",
        category="BIRMINGHAM",
    )

    assert _feature(client, prop, "-1.8904", "52.4862")["municipality"] == "birmingham"


def test_a_valuation_roll_point_still_names_its_municipality(client, db_session):
    """Roll rows name their municipality in the source; the database still holds them."""
    prop = _sale(
        db_session,
        country="ZA",
        lon="22.1265",
        lat="-34.1831",
        source="valuation_roll_mosselbay",
        category="RESIDENTIAL",
    )

    assert _feature(client, prop, "22.1265", "-34.1831")["municipality"] == "mosselbay"


# --------------------------------------------------- the coverage footprint


def _build_coverage(db_session) -> None:
    """
    Run the per-ingest coverage build, as scripts/build_coverage_summary.py does.

    The endpoint reads `coverage_by_region` rather than querying properties,
    because the concave hulls take 22 seconds over England and Wales' 15.7m
    rows. Tests therefore have to build the table the same way production does.
    """
    from sqlalchemy import text

    from scripts.build_coverage_summary import BY_REGION, LATEST

    db_session.execute(text("DROP TABLE IF EXISTS coverage_by_region"))
    db_session.execute(text(LATEST.replace("ON COMMIT DROP", "")))
    db_session.execute(text(BY_REGION))
    db_session.commit()


def test_coverage_serves_the_country_asked_for_not_south_africa(client, db_session):
    """
    The defect. This endpoint filtered on `valuation_roll_%` and read the region
    by stripping that prefix off the valuation source — South Africa's
    provenance scheme — so a UK caller got the Western Cape municipalities and
    the evaluation page captioned them "4 districts in United Kingdom".
    """
    _sale(
        db_session,
        country="GB",
        lon="-1.08",
        lat="53.96",
        source="land_registry_x",
        category="york",
    )
    _sale(
        db_session,
        country="ZA",
        lon="22.20",
        lat="-33.59",
        source="valuation_roll_oudtshoorn",
        category="RESIDENTIAL",
    )
    _build_coverage(db_session)

    names = [
        f["properties"]["municipality"]
        for f in client.get("/api/v1/map/coverage", params={"country": "GB"}).json()["features"]
    ]

    assert names == ["york"]
    assert "oudtshoorn" not in names


def test_coverage_still_serves_south_africa_when_asked(client, db_session):
    """The roll data is still in the database; it is just not the UK's."""
    _sale(
        db_session,
        country="ZA",
        lon="22.20",
        lat="-33.59",
        source="valuation_roll_oudtshoorn",
        category="RESIDENTIAL",
    )
    _build_coverage(db_session)

    features = client.get("/api/v1/map/coverage", params={"country": "ZA"}).json()["features"]

    assert [f["properties"]["municipality"] for f in features] == ["residential"]


def test_coverage_defaults_to_the_country_the_app_models(client, db_session):
    """No parameter is what the frontend actually sends."""
    _sale(
        db_session,
        country="GB",
        lon="-1.08",
        lat="53.96",
        source="land_registry_x",
        category="york",
    )
    _build_coverage(db_session)

    response = client.get("/api/v1/map/coverage")

    assert [f["properties"]["municipality"] for f in response.json()["features"]] == ["york"]


def test_a_region_carries_its_footprint_and_centre(client, db_session):
    _sale(
        db_session,
        country="GB",
        lon="-1.08",
        lat="53.96",
        source="land_registry_x",
        category="york",
    )
    _build_coverage(db_session)

    feature = client.get("/api/v1/map/coverage").json()["features"][0]

    assert feature["properties"]["properties_count"] == 1
    assert feature["properties"]["median_value"] == 250000.0
    centre = feature["properties"]["centre"]
    assert centre is not None and centre[0] == -1.08 and centre[1] == 53.96


def test_an_unmodelled_country_is_an_empty_collection_not_another_countrys_data(client, db_session):
    """
    The failure mode this replaces: the old endpoint could not return nothing,
    so a country it held no data for was served South Africa's.
    """
    _sale(
        db_session,
        country="GB",
        lon="-1.08",
        lat="53.96",
        source="land_registry_x",
        category="york",
    )
    _build_coverage(db_session)

    body = client.get("/api/v1/map/coverage", params={"country": "FR"}).json()

    assert body == {"type": "FeatureCollection", "features": []}
