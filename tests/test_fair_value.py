import os
from datetime import date

import h3
import numpy as np
import pandas as pd
import pytest

pytest.importorskip("lightgbm")

from app.infrastructure.ml.evaluation.harness import (  # noqa: E402
    AMENITY_FEATURES,
    ENVIRONMENT_FEATURES,
    IMPUTED_FEATURES,
    _design_matrix,
    fit_honest_model,
    prepare_model_columns,
    prepare_target_and_categories,
)
from app.infrastructure.ml.serving import fair_value  # noqa: E402
from app.infrastructure.ml.serving.fair_value import (  # noqa: E402
    FairValueModel,
    property_folds,
)

TOWNS = {"mossel_bay": (-34.18, 22.13, 13.4), "hessequa": (-34.08, 21.27, 12.6)}


def raw_rows(n_per_town=300, seed=0):
    """Rows shaped like the recommender's candidate query, before any derivation."""
    rng = np.random.default_rng(seed)
    rows = []
    for town, (lat0, lon0, level) in TOWNS.items():
        for _ in range(n_per_town):
            lat, lon = lat0 + rng.normal(0, 0.02), lon0 + rng.normal(0, 0.02)
            erf = float(rng.lognormal(6.2, 0.5))
            rows.append(
                {
                    "property_id": f"{town}-{len(rows)}",
                    "property_type": "house",
                    "erf_size_sq_m": erf,
                    "latitude": lat,
                    "longitude": lon,
                    "h3_8": h3.latlng_to_cell(lat, lon, 8),
                    "country_code": "ZA",
                    "category": "RESIDENTIAL",
                    "valuation_date": date(2023, 7, 1),
                    "municipality": town,
                    "structure": level + 0.5 * np.log(erf) / 6,
                    # What only this property knows: a model that trained on it can
                    # reproduce it, one that did not cannot.
                    "idiosyncratic": rng.normal(0, 0.8),
                    "building_count": np.nan,
                    "building_footprint_m2": np.nan,
                    "largest_building_m2": np.nan,
                    "footprint_ratio": np.nan,
                    "build_form": None,
                    "tenure": None,
                    "new_build": None,
                }
            )
    df = pd.DataFrame(rows)
    df["market_value"] = np.exp(df["structure"] + df["idiosyncratic"])
    for i, feature in enumerate(AMENITY_FEATURES + ENVIRONMENT_FEATURES):
        raw = feature.removeprefix("log_")
        df[raw] = rng.lognormal(6.0 + (i % 3) * 0.4, 0.5, size=len(df))
    return df


def training_frame(raw):
    df = prepare_model_columns(prepare_target_and_categories(raw.copy()))
    df[IMPUTED_FEATURES] = df[IMPUTED_FEATURES].fillna(df[IMPUTED_FEATURES].median())
    return df


@pytest.fixture(scope="module")
def fitted():
    raw = raw_rows()
    return FairValueModel.fit(training_frame(raw), country="ZA"), raw


def test_a_property_keeps_its_fold_across_sales_and_calls():
    ids = pd.Series(["a", "b", "a", "c", "b"])
    folds = property_folds(ids)
    assert folds[0] == folds[2] and folds[1] == folds[4]
    assert (property_folds(ids) == folds).all()


def test_folds_are_roughly_balanced():
    counts = np.bincount(property_folds(pd.Series(range(5000))), minlength=5)
    assert counts.min() > 850


def test_a_property_is_never_priced_by_a_model_that_trained_on_it(fitted):
    """
    The recommender prices its own training rows. A model that saw a property
    reproduces what only that property knows, and would call it fairly priced.
    """
    model, raw = fitted
    served = np.log(model.predict(raw)) - raw["structure"]
    served_memory = np.corrcoef(served, raw["idiosyncratic"])[0, 1]

    # The mistake this guards against, measured on the same rows so the test
    # demonstrably can tell the difference.
    df = training_frame(raw)
    encoder, lgbm, columns = fit_honest_model(df)
    in_sample = lgbm.predict(_design_matrix(df, encoder.transform(df))[columns])
    in_sample_memory = np.corrcoef(in_sample - raw["structure"], raw["idiosyncratic"])[0, 1]

    assert in_sample_memory > 0.4
    assert served_memory < 0.2


def test_serving_derives_rows_exactly_as_training_did(fitted):
    """The held-out score stored at training time is what the served path reproduces."""
    model, raw = fitted
    served = fair_value._accuracy(np.log(model.predict(raw)), np.log(raw["market_value"]))
    for metric, value in model.held_out_metrics.items():
        assert served[metric] == pytest.approx(value, abs=1e-9)


def test_predictions_align_to_the_candidate_index(fitted):
    model, raw = fitted
    shuffled = raw.sample(frac=1, random_state=1)
    out = model.predict(shuffled)
    assert out.index.equals(shuffled.index)
    assert np.allclose(out.loc[raw.index], model.predict(raw))


def test_a_missing_bundle_is_reported_not_papered_over(tmp_path, monkeypatch):
    from app.api.v1 import recommender
    from fastapi import HTTPException

    monkeypatch.setattr(fair_value, "MODEL_DIR", tmp_path)
    with pytest.raises(HTTPException) as err:
        recommender._require_fair_value_model("GB")
    assert err.value.status_code == 503
    assert "train_fair_value_models.py" in err.value.detail


def test_the_bundle_round_trips_and_is_reloaded_when_retrained(fitted, tmp_path, monkeypatch):
    model, raw = fitted
    monkeypatch.setattr(fair_value, "MODEL_DIR", tmp_path)
    model.save()
    loaded = fair_value.load_fair_value_model("ZA")
    assert np.allclose(loaded.predict(raw), model.predict(raw))
    assert fair_value.load_fair_value_model("ZA") is loaded

    model.save()
    path = fair_value.model_path("ZA")
    stat = path.stat()
    os.utime(path, (stat.st_atime, stat.st_mtime + 10))
    assert fair_value.load_fair_value_model("ZA") is not loaded
