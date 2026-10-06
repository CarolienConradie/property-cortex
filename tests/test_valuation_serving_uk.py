"""The serving path has to answer for a UK property.

`SINGLE_PROPERTY_QUERY` ended `AND v.source LIKE 'valuation_roll_%'`, which is
South Africa's provenance prefix. UK rows carry `land_registry_complete`, so
`load_property_row` returned None for every one of the 15.7m of them and
`GET /ml/valuation/{id}` answered 404:

    GB /api/v1/ml/valuation/15fead6e-... -> 404 "No real municipal valuation..."
    ZA /api/v1/ml/valuation/f60f11bb-... -> 200 {"predicted_value": 1031163.32}

A UK model was trained and scored — evaluation_report_GB.json reports a
spatial-block R² of 0.679 — and nothing served it.
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from app.infrastructure.db.models.property import Property, PropertyValuation

pytest.importorskip("lightgbm")

from app.infrastructure.ml.evaluation.harness import (  # noqa: E402
    COUNTRY_REGION_SQL,
    COUNTRY_SOURCES,
    DEFAULT_COUNTRY,
)
from app.infrastructure.ml.serving.valuation_model import load_property_row  # noqa: E402

# A Birmingham postcode, well inside the Price Paid coverage.
BIRMINGHAM = ("-1.8904", "52.4862")


def _uk_sale(db_session, *, sg_code: str, price: str, district: str = "birmingham"):
    """One UK address with one recorded Price Paid sale."""
    lon, lat = BIRMINGHAM
    prop = Property(
        id=uuid.uuid4(),
        sg_code_21=sg_code,
        country_code="GB",
        property_type="house",
        postcode="B1 1AA",
        latitude=Decimal(lat),
        longitude=Decimal(lon),
        location=f"SRID=4326;POINT({lon} {lat})",
        erf_size_sq_m=Decimal("320.00"),
        h3_8="8819518a8dfffff",
    )
    db_session.add(prop)
    db_session.flush()
    db_session.add(
        PropertyValuation(
            property_id=prop.id,
            valuation_date=date(2024, 6, 1),
            market_value=Decimal(price),
            # The provenance tag the national bulk loader writes.
            source="land_registry_complete",
            category=district.upper(),
        )
    )
    db_session.commit()
    return prop


def test_the_default_country_is_the_one_the_app_serves():
    assert DEFAULT_COUNTRY == "GB"


def test_south_africa_is_no_longer_a_known_country():
    assert "ZA" not in COUNTRY_SOURCES
    assert "ZA" not in COUNTRY_REGION_SQL
    assert set(COUNTRY_SOURCES) == set(COUNTRY_REGION_SQL)


def test_load_property_row_finds_a_uk_sale(db_session):
    """The regression: this returned None for every UK property."""
    prop = _uk_sale(db_session, sg_code="GB-LOAD-1", price="285000")

    row = load_property_row(db_session, prop.id)

    assert row is not None, "the serving query still cannot see a Price Paid sale"
    assert float(row["market_value"]) == 285000.0
    assert row["country_code"] == "GB"


def test_the_uk_region_comes_from_the_category_not_the_source(db_session):
    """
    UK rows all share one source (a Price Paid vintage) and carry their district
    in `category`. Reading the region from the source would collapse every UK
    property into one region.
    """
    prop = _uk_sale(db_session, sg_code="GB-LOAD-2", price="410000", district="leeds")

    row = load_property_row(db_session, prop.id)

    assert row is not None
    assert row["municipality"] == "leeds"


def test_the_served_row_carries_the_price_paid_attributes(db_session):
    """
    The UK model trains on build form, tenure and new-build status, so the served
    row has to offer the same columns or the design matrix will not line up with
    the fitted one.
    """
    prop = _uk_sale(db_session, sg_code="GB-LOAD-3", price="199950")

    row = load_property_row(db_session, prop.id)

    assert row is not None
    for column in ("build_form", "tenure", "new_build"):
        assert column in row.index, f"{column} missing from the served row"


def test_an_unknown_property_is_still_absent(db_session):
    assert load_property_row(db_session, uuid.uuid4()) is None


def test_a_model_refuses_to_value_another_countrys_property():
    """
    A fitted model does not fail when handed the wrong country's row — it
    returns a number. Serving the South African model a UK sale produced:

        predicted_value  47,744      recorded price  191,000
        interval         66,514 – 188,884            <- estimate below its own floor

    A confident answer in the wrong currency and price regime is worse than the
    404 it replaced, so the mismatch is refused explicitly.
    """
    import pandas as pd
    from app.infrastructure.ml.serving.valuation_model import (
        CountryMismatchError,
        ValuationModel,
    )

    model = ValuationModel(country="ZA")
    row = pd.Series({"country_code": "GB", "market_value": 191000.0})

    with pytest.raises(CountryMismatchError) as refused:
        model.explain(row)
    assert "ZA" in str(refused.value)
    assert "--country GB" in str(refused.value)


def test_a_model_that_does_not_say_what_it_was_fitted_on_is_refused():
    """
    Treating an unlabelled model as safe was the wrong default. The model on
    disk predated this field, so the guard read None, declined to fire, and the
    South African model went on pricing UK property. Every model without a
    recorded country is a pre-UK one, and the artifact is rebuilt by a script
    and never committed, so refusing it costs a retrain.
    """
    import pandas as pd
    from app.infrastructure.ml.serving.valuation_model import (
        CountryMismatchError,
        ValuationModel,
    )

    model = ValuationModel(country=None)
    row = pd.Series({"country_code": "GB", "market_value": 191000.0})

    with pytest.raises(CountryMismatchError) as refused:
        model.explain(row)
    assert "unrecorded" in str(refused.value)
