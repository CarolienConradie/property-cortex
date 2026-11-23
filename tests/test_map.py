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
