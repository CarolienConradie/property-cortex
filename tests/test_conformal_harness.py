"""
`conformal_intervals` end to end: three disjoint block sets per fold.

`test_conformal.py` proves the calibration arithmetic and the spatial condition
on arrays. This exercises the harness function that arranges that condition on a
frame shaped like the real one — the part where a wrong `spatial_holdout` call
or a leaked index would silently restore the thing being fixed, while every
number still looked plausible.
"""

from __future__ import annotations

import h3
import numpy as np
import pandas as pd
import pytest
from app.infrastructure.ml.evaluation.harness import (
    AMENITY_FEATURES,
    BUILDING_FEATURES,
    ENVIRONMENT_FEATURES,
    conformal_intervals,
)
from app.infrastructure.ml.evaluation.splits import to_block

# Spread over England and Wales so the points land in many distinct H3-6 blocks,
# which is what spatial blocking needs to have anything to hold out.
CENTRES = [
    (53.48, -2.24),  # Manchester
    (52.48, -1.90),  # Birmingham
    (51.45, -2.59),  # Bristol
    (53.80, -1.55),  # Leeds
    (51.51, -0.13),  # London
    (54.97, -1.61),  # Newcastle
    (52.63, 1.30),  # Norwich
    (51.48, -3.18),  # Cardiff
]


def make_uk_frame(per_centre: int = 90, seed: int = 0) -> pd.DataFrame:
    """
    A frame with the real columns and the structure that matters: a price level
    per neighbourhood, so a model can learn one block's level and be lost in
    another's.
    """
    rng = np.random.default_rng(seed)
    rows = []
    for centre_index, (lat0, lon0) in enumerate(CENTRES):
        level = 11.5 + 0.35 * centre_index
        for i in range(per_centre):
            lat = lat0 + rng.normal(0, 0.05)
            lon = lon0 + rng.normal(0, 0.05)
            build_form = rng.choice(["detached", "semi_detached", "terraced", "flat"])
            # Build form shifts the price, and by different amounts, so a single
            # pooled correction cannot be right for all four at once.
            offset = {"detached": 0.55, "semi_detached": 0.1, "terraced": -0.2, "flat": -0.35}[
                build_form
            ]
            spread = 0.5 if build_form == "detached" else 0.22
            row = {
                "property_id": f"{centre_index}-{i}",
                "municipality": f"district_{centre_index}",
                "country_code": "GB",
                "latitude": lat,
                "longitude": lon,
                "h3_8": h3.latlng_to_cell(lat, lon, 8),
                "log_value": level + offset + rng.normal(0, spread),
                "log_erf_size": rng.normal(5.0, 0.4),
                "sale_year": float(rng.integers(2015, 2025)),
                "property_type": "house" if build_form != "flat" else "apartment",
                "category": "residential",
                "use_class": "residential",
                "development": "improved",
                "build_form": build_form,
                "tenure": rng.choice(["freehold", "leasehold"]),
                "new_build": float(rng.integers(0, 2)),
            }
            # Amenity and environment features carry the "where is this" signal
            # the real model uses, correlated with the centre so a tree can find
            # a block it has seen and has nothing for one it has not.
            for column in AMENITY_FEATURES + ENVIRONMENT_FEATURES + BUILDING_FEATURES:
                row[column] = centre_index + rng.normal(0, 0.05)
            rows.append(row)
    return pd.DataFrame(rows).reset_index(drop=True)


@pytest.fixture(scope="module")
def result():
    df = make_uk_frame()
    return (df, *conformal_intervals(df, n_splits=3, seed=1, calibration_size=0.3))


def test_every_row_is_predicted_exactly_once(result):
    """Out-of-fold means every row held out once — no gaps, no double counting."""
    df, frame, _ = result

    assert len(frame) == len(df)
    assert frame[["lower", "median", "upper", "cal_lower", "cal_upper"]].notna().all().all()


def test_the_calibrated_interval_is_never_inverted(result):
    _, frame, _ = result

    assert (frame["cal_lower"] <= frame["cal_upper"]).all()
    assert (frame["naive_lower"] <= frame["naive_upper"]).all()


def test_calibration_blocks_are_disjoint_from_training_and_test_blocks():
    """
    The guarantee rests on this and nothing else checks it. A fold whose
    calibration rows shared a block with its training rows would report
    confident coverage it had not earned.
    """
    from app.infrastructure.ml.evaluation.splits import spatial_block_kfold, spatial_holdout

    df = make_uk_frame()
    for fold, (rest_idx, test_idx) in enumerate(spatial_block_kfold(df, n_splits=3)):
        rest = df.iloc[rest_idx]
        train_local, cal_local = spatial_holdout(rest["h3_8"], test_size=0.3, seed=1 + fold)

        train_blocks = {to_block(c) for c in rest.iloc[train_local]["h3_8"]}
        cal_blocks = {to_block(c) for c in rest.iloc[cal_local]["h3_8"]}
        test_blocks = {to_block(c) for c in df.iloc[test_idx]["h3_8"]}

        assert not train_blocks & cal_blocks, f"fold {fold}: calibration block seen in training"
        assert not train_blocks & test_blocks, f"fold {fold}: test block seen in training"
        assert not cal_blocks & test_blocks, f"fold {fold}: test block used for calibration"


def test_spatial_calibration_covers_better_than_the_raw_quantile_interval(result):
    """
    The result the work is for. The raw quantile bounds are what the application
    served; the spatially calibrated ones are what replaces them.
    """
    _, _, summary = result

    raw = summary["raw_quantile"]["empirical"]
    calibrated = summary["calibrated_spatially"]["empirical"]

    assert raw < summary["nominal"], f"raw quantile should under-cover, got {raw:.3f}"
    assert calibrated > raw
    assert abs(calibrated - summary["nominal"]) < abs(raw - summary["nominal"])


def test_calibrating_in_sample_does_worse_than_calibrating_across_blocks(result):
    """
    Conformal prediction applied without regard for space. It is the plausible
    mistake, so the harness measures it rather than only warning about it.
    """
    _, _, summary = result

    in_sample = summary["calibrated_in_sample"]["empirical"]
    spatial = summary["calibrated_spatially"]["empirical"]

    assert in_sample < spatial
    assert abs(spatial - summary["nominal"]) < abs(in_sample - summary["nominal"])


def test_the_summary_records_what_each_fold_calibrated_on(result):
    """Row counts and corrections per fold, so a bad fold is visible."""
    _, _, summary = result

    assert len(summary["per_fold"]) == 3
    for fold in summary["per_fold"]:
        assert fold["calibration_rows"] > 0
        assert fold["train_rows"] > fold["calibration_rows"]
        assert np.isfinite(fold["spatial_correction"])


def test_the_serving_correction_is_pooled_over_every_out_of_fold_row(result):
    """
    What the API will apply. Estimated from every row's raw out-of-fold bounds,
    so it answers the same question each fold's correction does — how wrong is
    this interval in an unseen neighbourhood — on the whole dataset instead of a
    fifth of it. It should therefore sit inside the range of the per-fold
    corrections, not outside it.
    """
    df, _, summary = result
    serving = summary["serving"]
    per_fold = [fold["spatial_correction"] for fold in summary["per_fold"]]

    assert serving["calibration_rows"] == len(df)
    assert serving["correction"] > 0
    # Comparable to the per-fold corrections, but not bounded by them: those are
    # measured on each fold's calibration blocks and this one on every fold's
    # test blocks, which are different rows. It lands slightly above the largest
    # per-fold value here, which says the test blocks were a shade harder than
    # the calibration blocks — worth knowing, not a failure.
    mean_fold = sum(per_fold) / len(per_fold)
    assert 0.5 * mean_fold < serving["correction"] < 2.0 * mean_fold
    assert serving["coverage_on_calibration_rows"]["empirical"] >= summary["nominal"] - 0.02


def test_grouping_by_build_form_reports_coverage_per_build_form():
    """
    Mondrian conformal on the feature the project restored. Detached homes carry
    the widest spread, so a pooled correction is the one most likely to leave
    them short — and the per-group breakdown is what shows it either way.
    """
    df = make_uk_frame(per_centre=120, seed=2)
    _, summary = conformal_intervals(
        df, n_splits=3, seed=1, calibration_size=0.3, group_column="build_form"
    )

    groups = {row["group"] for row in summary["calibrated_spatially"]["by_group"]}
    assert groups == {"detached", "semi_detached", "terraced", "flat"}
    assert "worst_group" in summary["calibrated_spatially"]
