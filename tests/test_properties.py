import uuid
from decimal import Decimal

from app.infrastructure.db.models.property import Property


def test_property_creation(db_session):
    prop = Property(
        id=uuid.uuid4(),
        sg_code_21="123456789012345678901",
        property_type="house",
        latitude=Decimal("-33.9249"),
        longitude=Decimal("18.4241"),
        location="SRID=4326;POINT(18.4241 -33.9249)",
        bedrooms=3,
        bathrooms=2,
        erf_size_sq_m=Decimal("500.00"),
    )
    db_session.add(prop)
    db_session.commit()

    saved = (
        db_session.query(Property).filter(Property.sg_code_21 == "123456789012345678901").first()
    )
    assert saved is not None
    assert saved.property_type == "house"
    assert saved.bedrooms == 3


def test_property_search_endpoint(client):
    response = client.get("/api/v1/properties/search?page=1&page_size=10")
    assert response.status_code == 200
    data = response.json()
    assert "total" in data
    assert "results" in data


def _property(db_session, *, sg_code: str, value: str, bedrooms: int, lon: str, lat: str):
    """One property with one valuation, so search has something to rank."""
    from datetime import date

    from app.infrastructure.db.models.property import PropertyValuation

    prop = Property(
        id=uuid.uuid4(),
        sg_code_21=sg_code,
        country_code="ZA",
        property_type="house",
        latitude=Decimal(lat),
        longitude=Decimal(lon),
        location=f"SRID=4326;POINT({lon} {lat})",
        bedrooms=bedrooms,
        erf_size_sq_m=Decimal("500.00"),
    )
    db_session.add(prop)
    db_session.flush()
    db_session.add(
        PropertyValuation(
            property_id=prop.id,
            valuation_date=date(2024, 1, 1),
            market_value=Decimal(value),
            source="valuation_roll_testtown",
        )
    )
    db_session.commit()
    return prop


def test_search_price_filters_are_applied(client, db_session):
    """They were declared, documented in the schema, and ignored entirely."""
    _property(db_session, sg_code="PRICE-LOW", value="500000", bedrooms=2, lon="18.1", lat="-33.1")
    _property(
        db_session, sg_code="PRICE-HIGH", value="9000000", bedrooms=5, lon="18.2", lat="-33.2"
    )

    codes = lambda r: {x["sg_code_21"] for x in r.json()["results"]}  # noqa: E731

    assert codes(client.get("/api/v1/properties/search?max_price=1000000")) == {"PRICE-LOW"}
    assert codes(client.get("/api/v1/properties/search?min_price=1000000")) == {"PRICE-HIGH"}


def test_search_sorts_by_the_requested_column(client, db_session):
    _property(db_session, sg_code="SORT-A", value="500000", bedrooms=2, lon="18.3", lat="-33.3")
    _property(db_session, sg_code="SORT-B", value="9000000", bedrooms=5, lon="18.4", lat="-33.4")

    asc = client.get("/api/v1/properties/search?sort_by=market_value&sort_order=asc")
    assert [r["sg_code_21"] for r in asc.json()["results"]] == ["SORT-A", "SORT-B"]

    desc = client.get("/api/v1/properties/search?sort_by=market_value&sort_order=desc")
    assert [r["sg_code_21"] for r in desc.json()["results"]] == ["SORT-B", "SORT-A"]


def test_search_rejects_an_unknown_sort_column():
    """The value reaches ORDER BY, so it is a whitelist rather than a passthrough."""
    from app.api.v1.properties import SORTABLE

    assert "created_at" in SORTABLE
    assert "; DROP TABLE properties" not in SORTABLE


def test_search_rejects_an_unknown_sort_column_over_http(client):
    response = client.get("/api/v1/properties/search?sort_by=1;DROP+TABLE+properties")
    assert response.status_code == 400
    assert "Cannot sort by" in response.json()["detail"]


def test_search_paginates_deterministically(client, db_session):
    """Without a total ordering, LIMIT/OFFSET may repeat and skip rows."""
    for i in range(6):
        _property(
            db_session,
            sg_code=f"PAGE-{i}",
            value=str(100000 * (i + 1)),
            bedrooms=i,
            lon=f"18.{50 + i}",
            lat=f"-33.{50 + i}",
        )

    seen = []
    for page in (1, 2, 3):
        response = client.get(f"/api/v1/properties/search?page={page}&page_size=2&sort_by=bedrooms")
        seen += [r["sg_code_21"] for r in response.json()["results"]]

    assert len(seen) == len(set(seen)), f"pagination repeated a row: {seen}"


def test_missing_property_is_a_real_404(client):
    """It used to `return {...}, 404`, which FastAPI serialises as a 200 array."""
    response = client.get(f"/api/v1/properties/{uuid.uuid4()}")
    assert response.status_code == 404

    response = client.get(f"/api/v1/properties/{uuid.uuid4()}/valuation")
    assert response.status_code == 404


def test_coverage_is_a_clear_503_before_the_summary_is_built(client):
    """Not a fallback to the live query: that query is the one that hangs."""
    response = client.get("/api/v1/properties/coverage?country=ZA")
    assert response.status_code == 503
    assert "build_coverage_summary.py" in response.json()["detail"]


def test_coverage_reads_the_summary_scoped_to_one_country(client, db_session):
    from sqlalchemy import text

    db_session.execute(
        text(
            """
            CREATE TABLE coverage_by_region (
                country_code text, municipality text, properties bigint, h3_cells bigint,
                min_value numeric, median_value double precision, max_value numeric,
                roll_year int
            )
            """
        )
    )
    db_session.execute(
        text(
            "CREATE TABLE coverage_by_type "
            "(country_code text, property_type text, n bigint, median_value double precision)"
        )
    )
    db_session.execute(
        text(
            """
            INSERT INTO coverage_by_region VALUES
                ('ZA', 'mosselbay', 41572, 900, 5000, 885000, 90000000, 2022),
                ('ZA', 'hessequa',  19875, 400, 4000, 483000, 20000000, 2022),
                ('GB', 'brighton and hove', 120000, 300, 50000, 350000, 9000000, NULL)
            """
        )
    )
    db_session.execute(text("INSERT INTO coverage_by_type VALUES ('ZA', 'house', 50000, 700000)"))
    db_session.commit()

    body = client.get("/api/v1/properties/coverage?country=za").json()

    assert [m["municipality"] for m in body["municipalities"]] == ["mosselbay", "hessequa"]
    assert body["total_properties"] == 41572 + 19875
    assert body["municipalities"][0]["median_value"] == 885000.0
    assert body["property_types"] == [
        {"property_type": "house", "n": 50000, "median_value": 700000.0}
    ]


def _statements(db_session, call):
    """Every SQL statement `call()` emits, captured off the live connection."""
    from sqlalchemy import event

    seen: list[str] = []
    conn = db_session.connection()

    def record(conn, cursor, statement, parameters, context, executemany):
        seen.append(statement)

    event.listen(conn, "before_cursor_execute", record)
    try:
        call()
    finally:
        event.remove(conn, "before_cursor_execute", record)
    return seen


def test_search_total_does_not_join_the_lateral_without_a_price_filter(client, db_session):
    """
    The row count used to wrap the whole statement, LATERAL included, so Postgres
    ran the correlated subquery once per property purely to produce `total`:

        Aggregate (actual time=171999.794..171999.796)
          -> Limit (actual time=0.008..0.008 rows=1 loops=15797742)
        Execution Time: 171999.909 ms

    Counting the properties directly took the same query to 435ms. Nothing about
    the result changes, so this guards the plan rather than the number.
    """
    _property(db_session, sg_code="CNT-1", value="500000", bedrooms=2, lon="19.1", lat="-34.1")

    statements = _statements(
        db_session, lambda: client.get("/api/v1/properties/search?page_size=5")
    )
    counts = [s for s in statements if "count(" in s.lower()]
    assert counts, "expected the endpoint to issue a count"
    for statement in counts:
        assert "LATERAL" not in statement.upper(), (
            "the row count is dragging the LATERAL across every property again:\n" + statement
        )


def test_search_total_still_honours_a_price_filter(client, db_session):
    """
    The count may only skip the LATERAL when nothing filters on the joined value.
    With a price bound it has to keep it, or `total` would count rows the results
    exclude.
    """
    _property(db_session, sg_code="CNT-LOW", value="400000", bedrooms=2, lon="19.2", lat="-34.2")
    _property(db_session, sg_code="CNT-HIGH", value="8000000", bedrooms=5, lon="19.3", lat="-34.3")

    body = client.get("/api/v1/properties/search?max_price=1000000").json()
    assert body["total"] == len(body["results"]) == 1
    assert body["results"][0]["sg_code_21"] == "CNT-LOW"


def test_search_total_counts_every_matching_property(client, db_session):
    """`total` must still describe the filtered set, not the whole table."""
    for i in range(3):
        _property(
            db_session,
            sg_code=f"CNT-ZA-{i}",
            value="750000",
            bedrooms=3,
            lon=f"19.{60 + i}",
            lat=f"-34.{60 + i}",
        )

    everything = client.get("/api/v1/properties/search?page_size=1").json()
    za = client.get("/api/v1/properties/search?country=ZA&page_size=1").json()
    gb = client.get("/api/v1/properties/search?country=GB&page_size=1").json()

    assert everything["total"] >= 3
    assert za["total"] >= 3
    assert gb["total"] == 0
    assert za["total"] + gb["total"] == everything["total"]
