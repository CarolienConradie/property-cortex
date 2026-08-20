from datetime import date

import pandas as pd
import pytest
from app.infrastructure.ml.growth import (
    MAX_ANNUAL_GROWTH,
    MIN_MONTHS_BETWEEN_SALES,
    MIN_PAIRS_FOR_INDEX,
    _build_pairs,
)


def make_sales(rows):
    df = pd.DataFrame(
        rows, columns=["property_id", "region", "property_type", "sale_date", "price"]
    )
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    df["price"] = df["price"].astype(float)
    return df


def test_pairs_consecutive_sales_at_the_same_address():
    df = make_sales(
        [
            ("a", "york", "house", date(2010, 1, 1), 200_000),
            ("a", "york", "house", date(2020, 1, 1), 400_000),
        ]
    )
    pairs = _build_pairs(df)
    assert len(pairs) == 1
    # doubling over ~10 years is about 7.2% a year
    assert pairs["annual_growth"].iloc[0] == pytest.approx(0.0718, abs=0.002)


def test_a_property_sold_once_contributes_nothing():
    """The whole method rests on comparing a property against itself."""
    df = make_sales([("a", "york", "house", date(2010, 1, 1), 200_000)])
    assert _build_pairs(df).empty


def test_quick_resales_are_excluded():
    """A flip months apart reflects the transaction, not the market."""
    df = make_sales(
        [
            ("a", "york", "house", date(2020, 1, 1), 200_000),
            ("a", "york", "house", date(2020, 4, 1), 260_000),
        ]
    )
    assert _build_pairs(df).empty


def test_implausible_moves_are_trimmed():
    """A 10x jump in two years is a data error or a rebuilt property."""
    df = make_sales(
        [
            ("a", "york", "house", date(2018, 1, 1), 100_000),
            ("a", "york", "house", date(2020, 1, 1), 1_000_000),
        ]
    )
    assert _build_pairs(df).empty


def test_pairs_do_not_cross_properties():
    """Two different addresses must never be compared to each other."""
    df = make_sales(
        [
            ("a", "york", "house", date(2010, 1, 1), 200_000),
            ("b", "york", "house", date(2020, 1, 1), 900_000),
        ]
    )
    assert _build_pairs(df).empty


def test_three_sales_yield_two_pairs():
    df = make_sales(
        [
            ("a", "york", "house", date(2005, 1, 1), 100_000),
            ("a", "york", "house", date(2012, 1, 1), 160_000),
            ("a", "york", "house", date(2020, 1, 1), 240_000),
        ]
    )
    assert len(_build_pairs(df)) == 2


def test_thresholds_are_set_to_refuse_a_handful_of_pairs():
    """
    South Africa produced exactly one pair — a parcel appearing in two municipal
    rolls — and an unguarded index reported it as 20.4% national growth. The
    floor exists so one duplicate cannot become a market trend.
    """
    assert MIN_PAIRS_FOR_INDEX >= 100
    assert MIN_MONTHS_BETWEEN_SALES >= 12
    assert MAX_ANNUAL_GROWTH <= 1.0
