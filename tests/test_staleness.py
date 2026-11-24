"""
Whether the served model admits how old it is.

The temporal evaluation measured a model that drifts low by roughly whatever
the market rose since it was fitted — 2.5% after a year, 21.7% after seven.
Nothing retrains it, and on free infrastructure nothing can: the database is
19 GB and lives on one machine. So the mitigation is that every prediction says
how far past its training data it is being asked to reach.

The risk worth testing is a staleness check that reports comfortable numbers:
one that measures the fit date instead of the data, or that guesses a drift it
never measured, is worse than none at all.
"""

from __future__ import annotations

from datetime import date

from app.infrastructure.ml.serving.staleness import (
    MAX_ACCEPTABLE_BIAS,
    describe,
    expected_bias,
    years_of_drift,
)

# The measured curve, from evaluation_report_GB.json -> temporal_evaluation.
CURVE = [
    {"years_ahead": 1, "median_bias": -0.0253},
    {"years_ahead": 2, "median_bias": -0.0667},
    {"years_ahead": 3, "median_bias": -0.1411},
    {"years_ahead": 4, "median_bias": -0.2322},
    {"years_ahead": 7, "median_bias": -0.2445},
]


# ------------------------------------------------------------------- the age


def test_age_is_measured_against_the_data_not_the_fit():
    """
    The failure this is built to avoid. A model refitted today on data ending in
    2024 is two years stale in the way that matters, and a check that looked at
    the fit date would call it new.
    """
    assert years_of_drift(2024, date(2026, 11, 24)) == 2
    assert years_of_drift(2026, date(2026, 11, 24)) == 0


def test_a_model_trained_on_data_from_the_future_is_not_negatively_stale():
    assert years_of_drift(2027, date(2026, 11, 24)) == 0


def test_an_unknown_training_horizon_is_none_rather_than_zero():
    """Zero would read as "brand new", which is the opposite of what it means."""
    assert years_of_drift(None, date(2026, 11, 24)) is None


# ----------------------------------------------------------------- the drift


def test_the_drift_is_read_from_the_measured_curve():
    assert expected_bias(1, CURVE) == -0.0253
    assert expected_bias(4, CURVE) == -0.2322


def test_between_measured_points_it_interpolates():
    # Halfway between year 1 (-2.53%) and year 2 (-6.67%).
    assert expected_bias(1.5, CURVE) == -0.046


def test_below_the_first_measured_year_it_scales_from_no_drift():
    assert expected_bias(0, CURVE) == 0.0
    assert expected_bias(0.5, CURVE) == -0.01265


def test_past_the_last_measured_year_it_holds_flat_rather_than_extrapolating():
    """
    The curve plateaus after year four. Continuing the early trend would claim a
    drift the evaluation never measured, and would overstate it.
    """
    assert expected_bias(7, CURVE) == -0.2445
    assert expected_bias(30, CURVE) == -0.2445


def test_without_a_measured_curve_there_is_no_drift_figure():
    assert expected_bias(3, None) is None
    assert expected_bias(3, []) is None


# --------------------------------------------------------------- the verdict


def test_a_model_a_year_past_its_data_is_not_yet_stale():
    report = describe("2026-01-01T00:00:00+00:00", 2025, CURVE, now=date(2026, 6, 1))

    assert report["years_past_training_data"] == 1
    assert report["expected_bias"] == -0.0253
    assert report["stale"] is False
    assert "within the 5%" in report["staleness_note"]


def test_a_model_three_years_past_its_data_is_stale_and_says_why():
    report = describe("2023-01-01T00:00:00+00:00", 2023, CURVE, now=date(2026, 6, 1))

    assert report["years_past_training_data"] == 3
    assert report["stale"] is True
    note = report["staleness_note"]
    assert "14% downward drift" in note
    assert "sale_year cannot extrapolate" in note
    assert "2023" in note


def test_the_threshold_is_crossed_between_the_first_and_second_year():
    """
    Which is what makes this an annual model, and the claim the README makes.
    """
    assert abs(expected_bias(1, CURVE)) < MAX_ACCEPTABLE_BIAS
    assert abs(expected_bias(2, CURVE)) > MAX_ACCEPTABLE_BIAS


def test_an_unmeasured_model_is_unknown_rather_than_fresh():
    """
    The dangerous default. Reporting `stale: false` for a model nothing has
    measured would be a reassurance with no evidence under it.
    """
    report = describe("2020-01-01T00:00:00+00:00", 2019, None, now=date(2026, 6, 1))

    assert report["stale"] is None
    assert "no temporal evaluation" in report["staleness_note"]


def test_a_model_with_no_recorded_dates_still_answers():
    """An artifact fitted before any of this existed must not break the endpoint."""
    report = describe(None, None, CURVE, now=date(2026, 6, 1))

    assert report["age_days"] is None
    assert report["stale"] is None


def test_the_age_in_days_tracks_the_fit_date():
    report = describe("2026-01-01T00:00:00+00:00", 2025, CURVE, now=date(2026, 6, 1))

    assert report["age_days"] == 151
