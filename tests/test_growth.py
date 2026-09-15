import uuid
from datetime import date
from decimal import Decimal

import pytest
from app.infrastructure.ml import growth
from app.infrastructure.ml.growth import (
    MAX_ANNUAL_GROWTH,
    MIN_MONTHS_BETWEEN_SALES,
    MIN_PAIRS_FOR_INDEX,
    GrowthSummaryMissingError,
    build_growth_summary,
    load_growth,
)


@pytest.fixture
def small_floors(monkeypatch):
    """The real floors need hundreds of sales; the rules are the same at one."""
    monkeypatch.setattr(growth, "MIN_PAIRS_FOR_INDEX", 1)
    monkeypatch.setattr(growth, "MIN_PAIRS_PER_REGION", 1)


def add_sales(db, *addresses, region="york"):
    """Each address is a list of (date, price) sales at one property."""
    from app.infrastructure.db.models.property import Property, PropertyValuation

    for sales in addresses:
        prop = Property(
            id=uuid.uuid4(),
            sg_code_21=f"GB-test-{uuid.uuid4()}",
            country_code="GB",
            property_type="house",
            latitude=Decimal("53.96"),
            longitude=Decimal("-1.08"),
            location="SRID=4326;POINT(-1.08 53.96)",
        )
        db.add(prop)
        db.flush()
        db.add_all(
            PropertyValuation(
                property_id=prop.id,
                valuation_date=sold,
                market_value=Decimal(price),
                source="land_registry_complete",
                category=region.upper(),
            )
            for sold, price in sales
        )
    db.flush()


def built(db, country="GB"):
    build_growth_summary(db)
    return load_growth(db, country)


def test_pairs_consecutive_sales_at_the_same_address(db_session, small_floors):
    add_sales(db_session, [(date(2010, 1, 1), 200_000), (date(2020, 1, 1), 400_000)])
    result = built(db_session)
    assert result.pairs == 1
    # doubling over ~10 years is about 7.2% a year
    assert result.by_region["york"] == pytest.approx(0.0718, abs=0.002)


def test_a_property_sold_once_contributes_nothing(db_session, small_floors):
    """The whole method rests on comparing a property against itself."""
    add_sales(db_session, [(date(2010, 1, 1), 200_000)], [(date(2020, 1, 1), 900_000)])
    result = built(db_session)
    assert result.by_region == {}
    assert "more than one recorded price" in result.reason


def test_quick_resales_are_excluded(db_session, small_floors):
    """A flip months apart reflects the transaction, not the market."""
    add_sales(db_session, [(date(2020, 1, 1), 200_000), (date(2020, 4, 1), 260_000)])
    result = built(db_session)
    assert result.pairs == 0
    assert result.by_region == {}
    # A repeat sale exists, so the reason is too few usable pairs, not none at all.
    assert "usable sale pairs" in result.reason


def test_implausible_moves_are_trimmed(db_session, small_floors):
    """A 10x jump in two years is a data error or a rebuilt property."""
    add_sales(
        db_session,
        [(date(2018, 1, 1), 100_000), (date(2020, 1, 1), 1_000_000)],
        [(date(2010, 1, 1), 200_000), (date(2020, 1, 1), 400_000)],
    )
    assert built(db_session).pairs == 1


def test_three_sales_yield_two_pairs(db_session, small_floors):
    add_sales(
        db_session,
        [(date(2005, 1, 1), 100_000), (date(2012, 1, 1), 160_000), (date(2020, 1, 1), 240_000)],
    )
    assert built(db_session).pairs == 2


def test_thin_regions_and_thin_countries_get_no_figure(db_session, monkeypatch):
    monkeypatch.setattr(growth, "MIN_PAIRS_FOR_INDEX", 1)
    monkeypatch.setattr(growth, "MIN_PAIRS_PER_REGION", 2)
    pair = [(date(2010, 1, 1), 200_000), (date(2020, 1, 1), 300_000)]
    add_sales(db_session, pair, pair, region="york")
    add_sales(db_session, pair, region="blackpool")
    assert set(built(db_session).by_region) == {"york"}

    monkeypatch.setattr(growth, "MIN_PAIRS_FOR_INDEX", 10)
    result = built(db_session)
    assert result.by_region == {}
    assert "below the 10 needed" in result.reason


def test_a_country_with_no_prices_is_recorded_as_unmeasurable(db_session, small_floors):
    result = built(db_session, country="ZA")
    assert result.by_region == {}
    assert result.reason


def test_an_unbuilt_summary_is_an_error_not_an_absence_of_growth(db_session):
    with pytest.raises(GrowthSummaryMissingError):
        load_growth(db_session, "GB")


def test_thresholds_are_set_to_refuse_a_handful_of_pairs():
    """
    South Africa produced exactly one pair — a parcel appearing in two municipal
    rolls — and an unguarded index reported it as 20.4% national growth. The
    floor exists so one duplicate cannot become a market trend.
    """
    assert MIN_PAIRS_FOR_INDEX >= 100
    assert MIN_MONTHS_BETWEEN_SALES >= 12
    assert MAX_ANNUAL_GROWTH <= 1.0


def test_the_endpoints_name_the_build_step_when_the_summary_is_missing(db_session):
    from app.api.v1 import recommender
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as err:
        recommender._require_growth(db_session, "GB")
    assert err.value.status_code == 503
    assert "build_growth_summary.py" in err.value.detail
