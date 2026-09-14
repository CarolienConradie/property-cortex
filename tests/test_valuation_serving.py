import h3
import numpy as np
import pandas as pd
import pytest

pytest.importorskip("lightgbm")
pytest.importorskip("shap")

from app.infrastructure.ml.evaluation.harness import (  # noqa: E402
    AMENITY_FEATURES,
    ENVIRONMENT_FEATURES,
    TIME_FEATURES,
    add_roll_category_features,
)
from app.infrastructure.ml.serving.valuation_model import (  # noqa: E402
    LOWER_QUANTILE,
    UPPER_QUANTILE,
    ValuationModel,
)

OUDTSHOORN = (-33.59, 22.20)
CALEDON = (-34.23, 19.43)


def make_frame(n_per_town=120, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for town, (lat0, lon0), level in (
        ("oudtshoorn", OUDTSHOORN, 12.5),
        ("theewaterskloof", CALEDON, 11.8),
    ):
        for _ in range(n_per_town):
            lat = lat0 + rng.normal(0, 0.02)
            lon = lon0 + rng.normal(0, 0.02)
            erf = float(rng.lognormal(6.2, 0.5))
            log_value = level + 0.4 * np.log(erf) / 6 + rng.normal(0, 0.3)
            rows.append(
                {
                    "property_id": f"{town}-{len(rows)}",
                    "municipality": town,
                    "property_type": "house",
                    "category": "RESIDENTIAL",
                    "latitude": lat,
                    "longitude": lon,
                    "h3_8": h3.latlng_to_cell(lat, lon, 8),
                    "erf_size_sq_m": erf,
                    "log_erf_size": np.log(erf),
                    "market_value": float(np.exp(log_value)),
                    "log_value": log_value,
                }
            )
    df = pd.DataFrame(rows)
    # The loader derives these from the raw category before casting it, so the
    # fixture does the same.
    df = add_roll_category_features(df)
    for col in ("property_type", "category", "municipality"):
        df[col] = df[col].astype("category")
    # Amenity and environment features are part of the design matrix; give the
    # fixture plausible values so the model sees the columns it does in production.
    for i, feature in enumerate(AMENITY_FEATURES + ENVIRONMENT_FEATURES):
        df[feature] = rng.lognormal(6.0 + (i % 3) * 0.4, 0.5, size=len(df))
    # Building features, with a sixth of rows missing — as for a municipality
    # without parcel outlines — so the fixture exercises the unimputed NaN path.
    footprint = rng.lognormal(4.8, 0.6, size=len(df))
    missing = rng.random(len(df)) < 1 / 6
    df["building_count"] = np.where(missing, np.nan, rng.integers(0, 4, size=len(df)))
    df["log_building_footprint_m2"] = np.where(missing, np.nan, np.log1p(footprint))
    df["log_largest_building_m2"] = np.where(missing, np.nan, np.log1p(footprint * 0.8))
    df["footprint_ratio"] = np.where(missing, np.nan, footprint / df["erf_size_sq_m"])
    # Sale year spread across a decade, as the UK data genuinely is.
    for feature in TIME_FEATURES:
        df[feature] = rng.integers(2014, 2025, size=len(df)).astype(float)
    return df


@pytest.fixture(scope="module")
def fitted():
    df = make_frame()
    return ValuationModel.fit(df, honest_metrics={"r2": 0.45, "median_abs_pct_error": 0.71}), df


def test_fit_produces_three_models_and_an_encoder(fitted):
    model, df = fitted
    assert model.median_model is not None
    assert model.lower_model is not None
    assert model.upper_model is not None
    assert model.encoder is not None
    assert model.n_training_rows == len(df)
    assert model.trained_at


def test_explain_returns_a_prediction_with_an_interval(fitted):
    model, df = fitted
    out = model.explain(df.iloc[0])

    assert out["predicted_value"] > 0
    assert out["interval"]["lower"] < out["interval"]["upper"]
    assert out["interval"]["nominal_coverage"] == pytest.approx(UPPER_QUANTILE - LOWER_QUANTILE)
    assert out["roll_value"] == pytest.approx(float(df.iloc[0]["market_value"]))
    assert out["ratio_to_roll"] is not None


def test_shap_contributions_are_additive(fitted):
    """
    SHAP's guarantee: base value + sum of contributions = the prediction. If this
    drifts, the explanation shown to a user no longer describes the number beside it.
    """
    model, df = fitted
    out = model.explain(df.iloc[5])

    base = out["explanation"]["base_log_value"]
    total = sum(c["log_contribution"] for c in out["explanation"]["contributions"])
    predicted_log = float(np.log(out["predicted_value"]))

    assert base + total == pytest.approx(predicted_log, abs=1e-2)


def test_contributions_cover_every_feature_and_are_sorted(fitted):
    model, df = fitted
    out = model.explain(df.iloc[7])
    features = [c["feature"] for c in out["explanation"]["contributions"]]

    assert set(features) == set(model.feature_columns)
    magnitudes = [abs(c["log_contribution"]) for c in out["explanation"]["contributions"]]
    assert magnitudes == sorted(magnitudes, reverse=True)


def test_leave_one_out_is_used_for_a_property_in_training(fitted):
    """
    A property that was in training must not contribute to the neighbourhood
    average used to explain it — otherwise it partly explains itself.
    """
    model, df = fitted
    out = model.explain(df.iloc[0])
    assert out["neighbourhood_leave_one_out"] is True


def test_leave_one_out_is_skipped_for_an_unvalued_property(fitted):
    model, df = fitted
    row = df.iloc[0].copy()
    row["market_value"] = None
    out = model.explain(row)

    assert out["neighbourhood_leave_one_out"] is False
    assert out["roll_value"] is None
    assert out["ratio_to_roll"] is None
    assert out["predicted_value"] > 0


def test_honest_metrics_travel_with_every_prediction(fitted):
    """A point estimate with a 71% median error must never be served bare."""
    model, df = fitted
    out = model.explain(df.iloc[0])
    assert out["model"]["honest_metrics"]["r2"] == 0.45
    assert out["model"]["honest_metrics"]["median_abs_pct_error"] == 0.71


def test_output_is_json_serialisable(fitted):
    """numpy scalars leaking into the payload break FastAPI's encoder."""
    import json

    model, df = fitted
    json.dumps(model.explain(df.iloc[0]), allow_nan=False)  # raises TypeError on numpy types


def test_a_missing_feature_value_still_renders_as_strict_json(fitted):
    """
    FastAPI renders with allow_nan=False, so one NaN in the payload is a 500.
    This test used plain json.dumps, which allows NaN, and so passed while the
    endpoint failed for every South African property (elevation is missing for
    all of them). A row with missing features must render, with those values null.
    """
    import json

    from fastapi.responses import JSONResponse

    model, df = fitted
    row = df.iloc[0].copy()
    for feature in ("building_count", "log_building_footprint_m2", "elevation_m"):
        row[feature] = np.nan

    out = model.explain(row)
    # Renders in the constructor, and raises ValueError on NaN exactly as the endpoint does.
    assert JSONResponse(out).body
    json.dumps(out, allow_nan=False)
    values = {c["feature"]: c["value"] for c in out["explanation"]["contributions"]}
    assert values["building_count"] is None


def test_round_trip_through_disk(fitted, tmp_path):
    model, df = fitted
    path = tmp_path / "valuation.joblib"
    model.save(path)
    reloaded = ValuationModel.load(path)

    assert reloaded.feature_columns == model.feature_columns
    assert reloaded.explain(df.iloc[3])["predicted_value"] == pytest.approx(
        model.explain(df.iloc[3])["predicted_value"]
    )
