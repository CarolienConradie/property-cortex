"""
The split that holds out the future, and the feature that cannot survive it.

Every evaluation in this project so far holds out *space* — a neighbourhood, a
district — and none holds out *time*. So the published figures describe a model
predicting an unseen area in the same period, which is not the question anyone
using the app is asking: a buyer wants today's price, and today is always after
the last row the model trained on.

Two separate claims are tested here.

The first is that the split is honest: no training row may be dated on or after
the year it is being tested against. A temporal split that leaks a single later
sale is worse than no temporal split, because it looks like the harder test and
is not.

The second is mechanical and is the reason this matters more than it sounds.
`sale_year` is a model feature, and a gradient-boosted tree cannot extrapolate
past the range it was fitted on: every split on `sale_year` saturates at the
largest value in training. Asked for 2026 by a model trained to 2018, the trees
answer as though it were 2018. `test_a_tree_cannot_see_past_its_last_training_year`
is that failure in miniature.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from app.infrastructure.ml.evaluation.splits import (
    NotEnoughPeriodsError,
    last_complete_year,
    temporal_splits,
)


def make_years_frame(first: int = 2010, last: int = 2024, per_year: int = 40) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    rows = []
    for year in range(first, last + 1):
        for _ in range(per_year):
            rows.append(
                {
                    "sale_year": float(year),
                    # Prices drift upward, as thirty years of nominal prices do.
                    "log_value": 11.0 + 0.06 * (year - first) + rng.normal(0, 0.1),
                }
            )
    return pd.DataFrame(rows).reset_index(drop=True)


# ------------------------------------------------------------------ the split


def test_no_training_row_is_dated_on_or_after_its_test_year():
    """
    The property the whole split exists for. One later sale in training and the
    evaluation is measuring the thing it was built to rule out.
    """
    df = make_years_frame()

    for train_idx, test_idx in temporal_splits(df, n_splits=5):
        test_year = df.iloc[test_idx]["sale_year"].unique()
        assert len(test_year) == 1, "a fold should test exactly one year"
        assert df.iloc[train_idx]["sale_year"].max() < test_year[0]


def test_each_fold_tests_a_later_year_than_the_last():
    df = make_years_frame()

    years = [df.iloc[test]["sale_year"].iloc[0] for _, test in temporal_splits(df, n_splits=5)]

    assert years == sorted(years)
    assert len(set(years)) == len(years)


def test_the_training_set_grows_as_the_origin_rolls_forward():
    """Expanding window, not sliding: every fold keeps all the history it has."""
    df = make_years_frame()

    sizes = [len(train) for train, _ in temporal_splits(df, n_splits=5)]

    assert sizes == sorted(sizes)
    assert sizes[0] < sizes[-1]


def test_the_test_years_are_the_most_recent_ones():
    df = make_years_frame(first=2010, last=2024)

    years = sorted(
        df.iloc[test]["sale_year"].iloc[0] for _, test in temporal_splits(df, n_splits=3)
    )

    assert years == [2022.0, 2023.0, 2024.0]


def test_a_partial_final_year_can_be_held_back():
    """
    2026 is in progress and carries about a quarter of a normal year's sales,
    weighted to whichever months have been registered. Scoring a fold on it
    would measure the reporting lag as much as the model.
    """
    df = make_years_frame(first=2010, last=2026)

    years = sorted(
        df.iloc[test]["sale_year"].iloc[0]
        for _, test in temporal_splits(df, n_splits=3, last_test_year=2025)
    )

    assert years == [2023.0, 2024.0, 2025.0]
    assert 2026.0 not in years


def test_too_few_years_is_refused_rather_than_quietly_reduced():
    """
    Silently returning two folds where five were asked for would publish a
    number under a label that says something else.
    """
    df = make_years_frame(first=2020, last=2022)

    with pytest.raises(NotEnoughPeriodsError, match="5"):
        list(temporal_splits(df, n_splits=5))


def test_a_fold_with_no_history_to_train_on_is_refused():
    df = make_years_frame(first=2020, last=2024)

    # Five test years out of five available would leave the first with no past.
    with pytest.raises(NotEnoughPeriodsError):
        list(temporal_splits(df, n_splits=5))


# ------------------------------------------------- finding the partial year


def test_the_year_still_filling_up_is_detected_from_the_row_counts():
    """
    Read from the data, not from the calendar. Price Paid registers a sale weeks
    to months after it completes, so the newest year is always short — and a
    hardcoded cutoff would be wrong by next quarter.
    """
    df = make_years_frame(first=2015, last=2025, per_year=800)
    partial = make_years_frame(first=2026, last=2026, per_year=200)  # a quarter of a year

    assert last_complete_year(pd.concat([df, partial])) == 2025


def test_two_thin_years_in_a_row_are_both_walked_back_past():
    df = make_years_frame(first=2015, last=2024, per_year=800)
    thin = pd.concat(
        [make_years_frame(first=2025, last=2025, per_year=150), make_years_frame(2026, 2026, 60)]
    )

    assert last_complete_year(pd.concat([df, thin])) == 2024


def test_a_full_final_year_is_kept():
    df = make_years_frame(first=2015, last=2025, per_year=800)

    assert last_complete_year(df) == 2025


def test_no_years_at_all_is_none_rather_than_a_guess():
    assert last_complete_year(pd.DataFrame({"sale_year": []})) is None


# ------------------------------------------------ skipping, rather than faking


def test_a_frame_with_too_few_years_skips_the_temporal_rows_without_failing():
    """
    South Africa's case: one roll year per municipality, so a temporal fold has
    nothing to train on. Omitting the strategy is the same choice the growth
    index makes for the same data — better than a fabricated row, and better
    than failing the whole report over one strategy.
    """
    from app.infrastructure.ml.evaluation.harness import run_evaluation

    from tests.test_conformal_harness import make_uk_frame

    df = make_uk_frame(per_centre=60)
    df["sale_year"] = 2021.0  # one year, as a valuation roll has

    report, _ = run_evaluation(db=None, df=df, n_splits=2)
    strategies = set(report.to_frame()["strategy"])

    assert "temporal" not in strategies
    assert {"random_kfold", "spatial_block", "cross_town"} <= strategies


def test_a_frame_with_years_is_scored_temporally():
    from app.infrastructure.ml.evaluation.harness import run_evaluation

    from tests.test_conformal_harness import make_uk_frame

    report, _ = run_evaluation(db=None, df=make_uk_frame(per_centre=60), n_splits=2)
    rows = report.to_frame()

    assert "temporal" in set(rows["strategy"])
    temporal = rows[(rows["strategy"] == "temporal") & (rows["model"] == "lightgbm")]
    assert len(temporal) == 1
    assert temporal["folds"].iloc[0] == 2


# ------------------------------------- why holding out time is a different test


def test_a_tree_cannot_see_past_its_last_training_year():
    """
    The mechanism, and the reason a temporal split is not just "another split".

    `sale_year` is a feature. A gradient-boosted tree partitions the feature
    space it was shown, so every split on `sale_year` saturates at the largest
    year in training: 2019 and 2026 land in the same leaf. The model does not
    decline to answer — it answers with the last year it knows, which on rising
    prices means a systematic under-prediction that grows with the horizon.

    Nothing about this is fixable by better hyperparameters. It is what trees
    are.
    """
    import lightgbm as lgb

    df = make_years_frame(first=2010, last=2024, per_year=200)
    train = df[df["sale_year"] <= 2018]

    model = lgb.LGBMRegressor(n_estimators=200, learning_rate=0.05, random_state=0, verbosity=-1)
    model.fit(train[["sale_year"]], train["log_value"])

    future = pd.DataFrame({"sale_year": [2019.0, 2022.0, 2026.0, 2050.0]})
    predictions = model.predict(future)

    # Every future year gets the same answer, and it is the last year it saw.
    assert np.allclose(predictions, predictions[0], atol=1e-6), predictions
    trained_to = float(model.predict(pd.DataFrame({"sale_year": [2018.0]}))[0])
    assert predictions[0] == pytest.approx(trained_to, abs=1e-6)

    # And on a rising market that answer is too low, by more each year.
    actual_2026 = 11.0 + 0.06 * (2026 - 2010)
    assert predictions[2] < actual_2026 - 0.3


def test_the_under_prediction_grows_with_the_forecast_horizon():
    """
    The shape of the failure, which is what the report should show: not a single
    bad score, but a bias that widens the further ahead you ask.
    """
    import lightgbm as lgb

    df = make_years_frame(first=2010, last=2024, per_year=200)
    train = df[df["sale_year"] <= 2018]
    model = lgb.LGBMRegressor(n_estimators=200, learning_rate=0.05, random_state=0, verbosity=-1)
    model.fit(train[["sale_year"]], train["log_value"])

    errors = []
    for year in (2019, 2021, 2023):
        test = df[df["sale_year"] == year]
        predicted = model.predict(test[["sale_year"]])
        errors.append(float(np.mean(test["log_value"].to_numpy() - predicted)))

    assert errors == sorted(errors), errors
    assert errors[-1] > errors[0]
