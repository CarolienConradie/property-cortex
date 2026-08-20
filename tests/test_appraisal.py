"""
Tests for the asking-price appraisal engine.

The behaviours pinned here are the ones that would fail silently in production:
a postcode that does not parse, a comparable set too thin to mean anything, and
the age adjustment that stops a 2021 sale from reading as today's price.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "backend"))

from app.infrastructure.ml.appraisal import (  # noqa: E402
    MIN_COMPARABLES,
    age_to_today,
    find_comparables,
    split_postcode,
    verdict,
)


def make_sales(postcode: str, n: int, price: float, property_type: str = "house", years_ago=0.5):
    return pd.DataFrame(
        {
            "postcode": [postcode] * n,
            "property_type": [property_type] * n,
            "market_value": [price] * n,
            "valuation_date": [
                pd.Timestamp(date.today()) - pd.Timedelta(days=int(years_ago * 365.25))
            ]
            * n,
        }
    )


class TestPostcodeParsing:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("BN1 3AN", ("BN1", "BN1 3", "BN1 3AN")),
            ("bn1 3an", ("BN1", "BN1 3", "BN1 3AN")),
            ("BN13AN", ("BN1", "BN1 3", "BN1 3AN")),
            ("EC1A 1BB", ("EC1A", "EC1A 1", "EC1A 1BB")),
            ("L3 8HA", ("L3", "L3 8", "L3 8HA")),
        ],
    )
    def test_parses_real_formats(self, raw, expected):
        assert split_postcode(raw) == expected

    @pytest.mark.parametrize("raw", ["", "NOTAPOSTCODE", "1234", "BN1", "90210"])
    def test_rejects_rubbish(self, raw):
        # Returning None matters: a silent pass would search the whole country.
        assert split_postcode(raw) is None


class TestComparables:
    def test_prefers_exact_postcode_when_it_has_enough(self):
        sales = pd.concat(
            [
                make_sales("BN1 3AN", MIN_COMPARABLES, 300_000),
                make_sales("BN1 9ZZ", 50, 900_000),
            ]
        )
        result = find_comparables(sales, "BN1 3AN", "house", annual_growth=0.05)
        assert result.level == "postcode"
        assert result.n == MIN_COMPARABLES
        assert result.median == 300_000

    def test_widens_when_exact_postcode_is_thin(self):
        sales = pd.concat(
            [
                make_sales("BN1 3AN", 2, 300_000),
                make_sales("BN1 3ZZ", 20, 320_000),
            ]
        )
        result = find_comparables(sales, "BN1 3AN", "house", annual_growth=0.05)
        assert result.level == "postcode_sector"
        assert any("too few" in note for note in result.notes)

    def test_reports_nothing_rather_than_reaching_nationwide(self):
        sales = make_sales("YO30 5GJ", 100, 250_000)
        result = find_comparables(sales, "BN1 3AN", "house", annual_growth=0.05)
        assert result.level == "none"
        assert result.n == 0
        assert result.median is None

    def test_rejects_unparseable_postcode(self):
        result = find_comparables(make_sales("BN1 3AN", 50, 300_000), "nonsense", "house")
        assert result.level == "none"
        assert "not a UK postcode" in result.notes[0]

    def test_excludes_sales_older_than_the_window(self):
        sales = pd.concat(
            [
                make_sales("BN1 3AN", 50, 200_000, years_ago=12),
                make_sales("BN1 3AN", MIN_COMPARABLES, 400_000, years_ago=1),
            ]
        )
        result = find_comparables(sales, "BN1 3AN", "house", annual_growth=0.0)
        assert result.n == MIN_COMPARABLES
        assert result.median == 400_000

    def test_falls_back_to_any_type_only_as_a_last_resort(self):
        sales = make_sales("BN1 3AN", 30, 250_000, property_type="apartment")
        result = find_comparables(sales, "BN1 3AN", "house", annual_growth=0.05)
        assert result.level == "postcode_district_any_type"


class TestAgeing:
    def test_uplifts_older_sales(self):
        sales = make_sales("BN1 3AN", 1, 100_000, years_ago=4)
        aged = age_to_today(
            sales["market_value"], sales["valuation_date"], 0.05, today=date.today()
        )
        # 100k compounding at 5% for four years.
        assert aged.iloc[0] == pytest.approx(100_000 * 1.05**4, rel=0.01)

    def test_zero_growth_leaves_prices_alone(self):
        sales = make_sales("BN1 3AN", 1, 100_000, years_ago=4)
        aged = age_to_today(sales["market_value"], sales["valuation_date"], 0.0)
        assert aged.iloc[0] == pytest.approx(100_000)

    def test_says_so_when_no_growth_rate_is_available(self):
        sales = make_sales("BN1 3AN", 20, 300_000)
        result = find_comparables(sales, "BN1 3AN", "house", annual_growth=None)
        assert result.aged_from_median is None
        # Silence here would let a stale benchmark pass as a current one.
        assert any("NOT age-adjusted" in note for note in result.notes)


class TestVerdict:
    @pytest.mark.parametrize(
        ("asking", "expected"),
        [
            (70_000, "well_below"),
            (85_000, "below"),
            (100_000, "about_right"),
            (115_000, "above"),
            (130_000, "well_above"),
        ],
    )
    def test_bands(self, asking, expected):
        assert verdict(asking, 100_000)["label"] == expected

    @pytest.mark.parametrize("benchmark", [None, 0, float("nan")])
    def test_no_benchmark_is_stated_not_guessed(self, benchmark):
        result = verdict(300_000, benchmark)
        assert result["label"] == "no_benchmark"
        assert result["difference_pct"] is None
