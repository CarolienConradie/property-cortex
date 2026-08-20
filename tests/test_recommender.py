import numpy as np
import pandas as pd
from app.infrastructure.ml.recommender import (
    DISTANCE_CAP_M,
    Preferences,
    apply_filters,
    explain,
    recommend,
    score_fit,
    score_value,
)


def frame():
    return pd.DataFrame(
        {
            "property_id": ["a", "b", "c", "d"],
            "municipality": ["york", "york", "blackpool", "blackpool"],
            "property_type": ["house", "apartment", "house", "house"],
            "market_value": [300_000.0, 200_000.0, 150_000.0, 900_000.0],
            "erf_size_sq_m": [500.0, 60.0, 400.0, 1200.0],
            "dist_beach_m": [20_000.0, 15_000.0, 300.0, 800.0],
            "dist_education_m": [200.0, 400.0, 3_000.0, 5_000.0],
            "dist_rail_m": [500.0, 300.0, 9_000.0, 12_000.0],
        }
    )


def test_wanting_a_beach_ranks_the_seaside_first():
    """The point of the product: preferences change the ordering."""
    top = recommend(frame(), Preferences(proximity={"beach": 1.0}), limit=1)
    assert top.iloc[0]["property_id"] == "c"


def test_wanting_a_school_ranks_differently_to_wanting_a_beach():
    beach = recommend(frame(), Preferences(proximity={"beach": 1.0}), limit=1)
    school = recommend(frame(), Preferences(proximity={"school": 1.0}), limit=1)
    assert beach.iloc[0]["property_id"] != school.iloc[0]["property_id"]


def test_hard_filters_are_never_traded_away():
    """A budget is a constraint, not a preference to be outweighed."""
    out = recommend(frame(), Preferences(max_price=250_000, proximity={"school": 1.0}))
    assert set(out["property_id"]) == {"b", "c"}
    assert out["market_value"].max() <= 250_000


def test_size_and_type_filters():
    out = apply_filters(frame(), Preferences(min_size_sq_m=450, property_types=["house"]))
    assert set(out["property_id"]) == {"a", "d"}


def test_distance_is_capped_so_one_remote_property_cannot_flatten_the_scale():
    df = frame()
    df.loc[0, "dist_beach_m"] = 500_000.0  # absurdly remote
    fit, _ = score_fit(df, Preferences(proximity={"beach": 1.0}))
    # c (300m) and d (800m) should still be clearly separated from each other
    assert fit[2] > fit[3] > fit[1]
    assert DISTANCE_CAP_M < 500_000


def test_value_score_prefers_underpriced_properties():
    df = frame()
    df["predicted_value"] = [450_000.0, 200_000.0, 150_000.0, 900_000.0]
    value = score_value(df)
    assert value.idxmax() == 0  # predicted 1.5x its price


def test_value_is_neutral_when_no_prediction_is_available():
    """Without a model estimate it must not silently rank on the other parts."""
    assert (score_value(frame()) == 0.5).all()


def test_growth_is_absent_not_zero_when_unmeasurable():
    """
    South Africa cannot support a growth figure. Scoring it as zero would
    silently penalise every property there; it must be dropped instead.
    """
    out = recommend(frame(), Preferences(proximity={"beach": 1.0}), growth_by_region={})
    assert out["growth_available"].eq(False).all()
    assert out["score_growth"].isna().all()
    assert out["score"].between(0, 1).all()


def test_growth_is_used_when_available():
    out = recommend(
        frame(),
        Preferences(proximity={"beach": 1.0}),
        growth_by_region={"york": 0.07, "blackpool": 0.05},
    )
    assert out["growth_available"].all()
    assert out["score_growth"].notna().all()


def test_a_preference_with_no_matching_feature_is_ignored_not_fatal():
    fit, breakdown = score_fit(frame(), Preferences(proximity={"ski_lift": 1.0}))
    assert (fit == 0.5).all()
    assert breakdown.empty or breakdown.shape[1] == 0


def test_explain_reports_the_actual_distances():
    out = recommend(frame(), Preferences(proximity={"beach": 1.0}), limit=1)
    detail = explain(out.iloc[0], Preferences(proximity={"beach": 1.0}))
    assert detail["proximity"][0]["preference"] == "beach"
    assert detail["proximity"][0]["metres"] == 300
    assert detail["growth_available"] is False


def test_empty_candidate_set_is_handled():
    out = recommend(frame(), Preferences(max_price=1.0))
    assert out.empty


def test_weights_shift_the_ranking():
    df = frame()
    df["predicted_value"] = [600_000.0, 200_000.0, 150_000.0, 900_000.0]
    beach_led = recommend(df, Preferences(proximity={"beach": 1.0}, fit_weight=5, value_weight=0.1))
    value_led = recommend(df, Preferences(proximity={"beach": 1.0}, fit_weight=0.1, value_weight=5))
    assert beach_led.iloc[0]["property_id"] == "c"
    assert value_led.iloc[0]["property_id"] == "a"


def test_scores_stay_within_range():
    out = recommend(frame(), Preferences(proximity={"beach": 1.0, "school": 0.5}))
    for column in ("score", "score_fit", "score_value"):
        assert out[column].between(0, 1).all()
    assert not out["score"].isna().any()
    assert np.isfinite(out["score"]).all()
