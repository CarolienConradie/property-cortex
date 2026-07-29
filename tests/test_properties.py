import uuid
from datetime import date
from decimal import Decimal
from app.infrastructure.db.models.property import Property


def test_property_creation(db_session):
    prop = Property(
        id=uuid.uuid4(),
        sg_code_21="123456789012345678901",
        property_type="house",
        latitude=Decimal("-33.9249"),
        longitude=Decimal("18.4241"),
        location=f"SRID=4326;POINT(18.4241 -33.9249)",
        bedrooms=3,
        bathrooms=2,
        erf_size_sq_m=Decimal("500.00"),
    )
    db_session.add(prop)
    db_session.commit()

    saved = db_session.query(Property).filter(Property.sg_code_21 == "123456789012345678901").first()
    assert saved is not None
    assert saved.property_type == "house"
    assert saved.bedrooms == 3


def test_property_search_endpoint(client):
    response = client.get("/api/v1/properties/search?page=1&page_size=10")
    assert response.status_code == 200
    data = response.json()
    assert "total" in data
    assert "results" in data
