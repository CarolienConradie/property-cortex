"""
What the API returns once the interval carries a conformal correction.

The arithmetic is tested in `test_conformal.py` and the spatial arrangement in
`test_conformal_harness.py`. This covers the serving edge: that a calibrated
model widens its band and says so, that an uncalibrated one degrades honestly
rather than claiming a guarantee it does not have, and that a build form absent
from calibration still gets a prediction.
"""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("lightgbm")
pytest.importorskip("shap")

from app.infrastructure.ml.evaluation.conformal import Calibration  # noqa: E402
from app.infrastructure.ml.serving.valuation_model import (  # noqa: E402
    ValuationModel,
    calibration_from_report,
)

from tests.test_valuation_serving import make_frame  # noqa: E402

METRICS = {
    "r2": 0.6788,
    "median_abs_pct_error": 0.2594,
    "interval_nominal_coverage": 0.8,
    "interval_empirical_coverage": 0.8,
}


@pytest.fixture(scope="module")
def frame():
    return make_frame()


@pytest.fixture(scope="module")
def uncalibrated(frame):
    return ValuationModel.fit(frame, honest_metrics=METRICS)


@pytest.fixture(scope="module")
def calibrated(frame):
    calibration = Calibration(alpha=0.2, correction=0.25, n=2_000_006)
    return ValuationModel.fit(frame, honest_metrics=METRICS, calibration=calibration)


def test_an_uncalibrated_model_does_not_claim_a_guarantee(uncalibrated, frame):
    """
    The interval the application served for a year. It is still servable — but
    it must say which method produced it, so a client cannot mistake a nominal
    80% for a measured one.
    """
    interval = uncalibrated.explain(frame.iloc[0])["interval"]

    assert interval["calibrated"] is False
    assert interval["method"] == "quantile_regression"
    assert "uncalibrated" not in interval


def test_a_calibrated_model_widens_its_band_and_reports_by_how_much(calibrated, frame):
    """
    A correction of 0.25 in log space widens the band by exp(0.5) either way, so
    the served interval must be strictly wider than the raw quantile pair it
    came from, and must carry both so the change is auditable.
    """
    interval = calibrated.explain(frame.iloc[0])["interval"]

    assert interval["calibrated"] is True
    assert interval["method"] == "conformalised_quantile_regression"
    assert interval["lower"] < interval["uncalibrated"]["lower"]
    assert interval["upper"] > interval["uncalibrated"]["upper"]
    assert interval["widened_by"] == pytest.approx(float(np.exp(0.5)), rel=1e-3)


def test_the_point_estimate_is_untouched_by_calibration(calibrated, uncalibrated, frame):
    """
    Calibration is about the interval. A prediction that moved when the
    uncertainty was recalibrated would mean the two were entangled.
    """
    row = frame.iloc[3]

    assert calibrated.explain(row)["predicted_value"] == pytest.approx(
        uncalibrated.explain(row)["predicted_value"]
    )


def test_the_served_interval_still_contains_the_point_estimate(calibrated, frame):
    """
    A widened interval cannot stop bracketing its own median. The uncalibrated
    bounds could cross it — a UK sale once came back with a point estimate below
    its own lower bound — and widening must not be what papers over that.
    """
    for i in range(12):
        out = calibrated.explain(frame.iloc[i])
        assert out["interval"]["lower"] <= out["predicted_value"] <= out["interval"]["upper"], out


def test_a_build_form_absent_from_calibration_falls_back_to_the_pooled_correction(frame):
    """
    Mondrian corrections are per build form, and the served row may carry one
    that calibration never saw — a vocabulary change, or a form too rare to
    calibrate. It must get the pooled correction, not an exception.
    """
    calibration = Calibration(
        alpha=0.2,
        correction=0.3,
        n=1000,
        group_corrections={"detached": 0.1, "terraced": 0.2},
        group_counts={"detached": 500, "terraced": 500},
    )
    model = ValuationModel.fit(frame, honest_metrics=METRICS, calibration=calibration)

    row = frame.iloc[0].copy()
    row["build_form"] = "houseboat"
    interval = model.explain(row)["interval"]

    # Pooled 0.3 either way: exp(0.6) rather than the detached 0.1's exp(0.2).
    assert interval["widened_by"] == pytest.approx(float(np.exp(0.6)), rel=1e-3)


def test_a_known_build_form_gets_its_own_correction(frame):
    calibration = Calibration(
        alpha=0.2,
        correction=0.3,
        n=1000,
        group_corrections={"detached": 0.1, "terraced": 0.2},
        group_counts={"detached": 500, "terraced": 500},
    )
    model = ValuationModel.fit(frame, honest_metrics=METRICS, calibration=calibration)

    row = frame.iloc[0].copy()
    row["build_form"] = "detached"

    assert model.explain(row)["interval"]["widened_by"] == pytest.approx(
        float(np.exp(0.2)), rel=1e-3
    )


# ------------------------------------------------- reading the artifact


def test_an_artifact_without_a_conformal_section_yields_no_calibration():
    """
    Every report generated before this work. The model then serves the interval
    exactly as it used to, rather than failing to train.
    """
    assert calibration_from_report({"cross_validation": []}) is None
    assert calibration_from_report({"conformal_intervals": {}}) is None


def test_the_serving_correction_is_read_back_with_its_groups():
    report = {
        "conformal_intervals": {
            "serving": {
                "alpha": 0.2,
                "correction": 0.1723,
                "calibration_rows": 2_000_006,
                "group_corrections": {"detached": 0.21, "flat": 0.14},
                "group_counts": {"detached": 700_000, "flat": 300_000},
                "pooled_groups": ["unknown"],
            }
        }
    }

    calibration = calibration_from_report(report)

    assert calibration is not None
    assert calibration.correction == pytest.approx(0.1723)
    assert calibration.n == 2_000_006
    assert calibration.group_corrections == {"detached": 0.21, "flat": 0.14}
    assert calibration.pooled_groups == ("unknown",)
    assert calibration.nominal_coverage == pytest.approx(0.8)


def test_a_group_the_report_pooled_is_served_the_pooled_correction():
    """
    `pooled_groups` is recorded so the report can say which groups its per-group
    guarantee does not cover; serving must treat them the same way.
    """
    calibration = Calibration(
        alpha=0.2,
        correction=0.3,
        n=1000,
        group_corrections={"detached": 0.1},
        pooled_groups=("unknown",),
    )

    assert calibration.correction_for("unknown") == 0.3
    assert calibration.correction_for("detached") == 0.1
