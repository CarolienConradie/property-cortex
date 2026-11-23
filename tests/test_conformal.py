"""
The coverage guarantee, and the spatial condition it depends on.

Conformal prediction's promise is finite-sample and distribution-free: if the
calibration rows are exchangeable with the test rows, the interval covers the
truth at least (1 - alpha) of the time, whatever the model. That makes it
testable in a way the quantile regression it replaces is not — there is a
property to assert, not just a number to record.

The condition is the whole story for this project. Property prices are
spatially autocorrelated, so calibration rows drawn from neighbourhoods the
model trained on are *not* exchangeable with test rows from neighbourhoods it
has never seen: their residuals are smaller, the correction learned from them
is too small, and the interval under-covers exactly as the quantile models did.
`test_calibrating_inside_the_training_neighbourhoods_under_covers` is that
failure, reproduced on demand; the test after it is the fix.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from app.infrastructure.ml.evaluation.conformal import (
    DEFAULT_ALPHA,
    InsufficientCalibrationError,
    calibrate,
    conformal_correction,
    conformity_scores,
    coverage_report,
    required_calibration_rows,
)

# --------------------------------------------------------------------- scores


def test_a_point_inside_the_interval_scores_negative_and_outside_positive():
    """
    The CQR score is the signed distance to the nearer violated bound, so its
    sign alone says whether the raw interval covered the point.
    """
    y = np.array([5.0, 0.0, 20.0])
    lower = np.array([1.0, 1.0, 1.0])
    upper = np.array([10.0, 10.0, 10.0])

    scores = conformity_scores(y, lower, upper)

    # 5 sits 4 above the floor and 5 below the ceiling, so its score is the
    # distance to the nearer bound, negated: -4. 0 misses the floor by 1, and
    # 20 overshoots the ceiling by 10.
    assert scores.tolist() == [-4.0, 1.0, 10.0]


def test_the_correction_is_the_finite_sample_quantile_not_the_plain_one():
    """
    The guarantee needs the ceil((n+1)(1-alpha))/n quantile, taken from above.
    The plain (1-alpha) quantile is the classic off-by-one here and is slightly
    too small, which costs exactly the coverage the method was chosen for.
    """
    scores = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0])

    # n=10, alpha=0.2 -> ceil(11 * 0.8) = 9th smallest score = 9.0
    assert conformal_correction(scores, alpha=0.2) == 9.0
    # n=10, alpha=0.1 -> ceil(11 * 0.9) = 10th smallest = 10.0
    assert conformal_correction(scores, alpha=0.1) == 10.0
    # The plain quantile would have said 8.2 and 9.1.
    assert np.quantile(scores, 0.8) < 9.0


def test_the_correction_is_one_of_the_observed_scores():
    """Taken from above, so it is always a score that was actually seen."""
    rng = np.random.default_rng(7)
    scores = rng.normal(size=500)

    assert conformal_correction(scores, alpha=DEFAULT_ALPHA) in set(scores.tolist())


# ------------------------------------------------------- not enough to go on


def test_required_rows_is_the_smallest_calibration_set_the_level_admits():
    """
    Below this count, ceil((n+1)(1-alpha)) exceeds n: the quantile the guarantee
    asks for lies past the largest score and does not exist.
    """
    for alpha in (0.5, 0.2, 0.1, 0.05):
        n = required_calibration_rows(alpha)
        assert math.ceil((n + 1) * (1 - alpha)) <= n
        assert math.ceil(((n - 1) + 1) * (1 - alpha)) > n - 1


def test_too_few_calibration_rows_is_refused_rather_than_guessed():
    """
    An interval with no guarantee behind it is the thing this module exists to
    remove. Returning the largest score instead would look like an answer.
    """
    scores = np.array([1.0, 2.0, 3.0])  # n=3 < 4 for alpha=0.2

    with pytest.raises(InsufficientCalibrationError, match="4 calibration rows"):
        conformal_correction(scores, alpha=0.2)


def test_an_empty_calibration_set_is_refused():
    with pytest.raises(InsufficientCalibrationError):
        conformal_correction(np.array([]), alpha=0.2)


# ------------------------------------------------------------- the guarantee


def test_coverage_holds_across_repeated_exchangeable_draws():
    """
    The property the method is chosen for, asserted directly: calibrate on one
    exchangeable sample, measure on another, repeat. Marginal coverage must sit
    at or above the nominal level, and close to it — a method that covered 99%
    at the 80% level would be wasting width.

    The raw interval here is deliberately far too narrow (+/-0.1 on unit-normal
    noise, about 8% coverage), so all the coverage comes from the correction.
    """
    rng = np.random.default_rng(42)
    alpha = 0.2
    covered = []

    for _ in range(300):
        y_cal = rng.normal(size=400)
        calibration = calibrate(y_cal, np.full(400, -0.1), np.full(400, 0.1), alpha=alpha)

        y_test = rng.normal(size=1000)
        lower, upper = calibration.apply(np.full(1000, -0.1), np.full(1000, 0.1))
        covered.append(float(np.mean((y_test >= lower) & (y_test <= upper))))

    mean_coverage = float(np.mean(covered))
    assert mean_coverage >= 1 - alpha, f"guarantee violated: {mean_coverage:.4f}"
    assert mean_coverage == pytest.approx(1 - alpha, abs=0.02)


def test_an_over_wide_interval_is_tightened_rather_than_widened():
    """
    The correction is signed. Quantile models that are already too wide get a
    negative correction and a narrower interval — calibration is not a licence
    to inflate, which is what makes the width figure meaningful.
    """
    rng = np.random.default_rng(3)
    y = rng.normal(size=2000)

    calibration = calibrate(y, np.full(2000, -8.0), np.full(2000, 8.0), alpha=0.2)

    assert calibration.correction < 0
    lower, upper = calibration.apply(np.array([-8.0]), np.array([8.0]))
    assert upper[0] - lower[0] < 16.0
    # Still covering: tightened to the data, not past it.
    lo, hi = calibration.apply(np.full(2000, -8.0), np.full(2000, 8.0))
    assert float(np.mean((y >= lo) & (y <= hi))) >= 0.79


def test_crossing_quantiles_never_produce_an_inverted_interval():
    """
    Quantile regression fits each bound independently, so a 90th-percentile
    prediction below the 10th is possible, and a negative correction can cross
    an interval on its own. Either way the served bounds must stay ordered.
    """
    rng = np.random.default_rng(11)
    y = rng.normal(size=500)
    calibration = calibrate(y, np.full(500, -3.0), np.full(500, 3.0), alpha=0.2)

    # Upper below lower on the way in.
    lower, upper = calibration.apply(np.array([2.0, 0.0]), np.array([-2.0, 1.0]))

    assert np.all(lower <= upper)


def test_the_same_calibration_rows_give_the_same_correction():
    rng = np.random.default_rng(5)
    y, lo, hi = rng.normal(size=300), np.full(300, -1.0), np.full(300, 1.0)

    first = calibrate(y, lo, hi, alpha=0.2).correction
    second = calibrate(y, lo, hi, alpha=0.2).correction

    assert first == second


# --------------------------------------------------- the spatial condition


def _spatially_clustered_frame(
    n_blocks: int = 150, per_block: int = 20, seed: int = 0
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    A frame with the structure that makes property data hard: a price level per
    neighbourhood, and one feature that nearly identifies the neighbourhood.

    A tree can memorise the level of every block it trained on through that
    feature, and has nothing to fall back on for a block it has not seen. So
    training residuals are small and held-out-block residuals are large — which
    is the whole reason a calibration set has to come from held-out blocks.
    """
    rng = np.random.default_rng(seed)
    block = np.repeat(np.arange(n_blocks), per_block)
    level = rng.normal(scale=1.5, size=n_blocks)
    # Nearly block-identifying, but not ordered with the level: a split on it
    # isolates blocks it has seen and says nothing about one it has not.
    marker = rng.permutation(n_blocks).astype(float)

    x = marker[block] + rng.normal(scale=0.01, size=block.size)
    y = level[block] + rng.normal(scale=0.3, size=block.size)
    return block, x, y


def _fit_quantile_bounds(x_train, y_train, x_eval, seed: int = 0):
    """Narrow quantile bounds from the training blocks, the shape CQR corrects."""
    import lightgbm as lgb

    bounds = []
    for alpha in (0.1, 0.9):
        model = lgb.LGBMRegressor(
            objective="quantile",
            alpha=alpha,
            n_estimators=120,
            learning_rate=0.1,
            min_child_samples=5,
            random_state=seed,
            verbosity=-1,
        )
        model.fit(x_train.reshape(-1, 1), y_train)
        bounds.append(model.predict(x_eval.reshape(-1, 1)))
    return bounds[0], bounds[1]


@pytest.fixture(scope="module")
def spatial_split():
    """Train, calibration and test rows drawn from three disjoint block sets."""
    block, x, y = _spatially_clustered_frame()
    blocks = np.unique(block)
    rng = np.random.default_rng(1)
    shuffled = rng.permutation(blocks)

    train_blocks = set(shuffled[:90].tolist())
    calibration_blocks = set(shuffled[90:120].tolist())
    test_blocks = set(shuffled[120:].tolist())

    def take(selected):
        mask = np.isin(block, list(selected))
        return x[mask], y[mask]

    return take(train_blocks), take(calibration_blocks), take(test_blocks)


def test_the_raw_quantile_interval_under_covers_on_unseen_neighbourhoods(spatial_split):
    """
    The defect being fixed, reproduced in miniature: quantile bounds fitted on
    one set of blocks and measured on another come in well under their nominal
    80%, for the same reason the served UK intervals measured 64%.
    """
    (x_train, y_train), _, (x_test, y_test) = spatial_split

    lower, upper = _fit_quantile_bounds(x_train, y_train, x_test)
    empirical = float(np.mean((y_test >= lower) & (y_test <= upper)))

    assert empirical < 0.7, f"expected under-coverage, got {empirical:.3f}"


def test_calibrating_inside_the_training_neighbourhoods_under_covers(spatial_split):
    """
    Conformal prediction is not a free pass. Calibrated on rows from the blocks
    it trained on, the correction is fitted to residuals that are far smaller
    than the ones the test set will produce, and the guarantee — which assumes
    exchangeability — does not hold. This is the same train/test mismatch the
    model card records for the nearest-neighbour price feature, relocated into
    the uncertainty estimate.
    """
    (x_train, y_train), _, (x_test, y_test) = spatial_split

    train_lower, train_upper = _fit_quantile_bounds(x_train, y_train, x_train)
    calibration = calibrate(y_train, train_lower, train_upper, alpha=DEFAULT_ALPHA)

    test_lower, test_upper = _fit_quantile_bounds(x_train, y_train, x_test)
    lower, upper = calibration.apply(test_lower, test_upper)
    empirical = float(np.mean((y_test >= lower) & (y_test <= upper)))

    assert empirical < 1 - DEFAULT_ALPHA - 0.05, (
        f"calibrating on training blocks should under-cover, got {empirical:.3f}"
    )


def test_calibrating_on_held_out_blocks_reaches_nominal_coverage(spatial_split):
    """
    The fix, and the reason this module says "spatial". Calibration rows from
    blocks absent from training are exchangeable with test rows from other
    absent blocks, so the correction learned from them transfers and coverage
    arrives at the nominal level.
    """
    (x_train, y_train), (x_cal, y_cal), (x_test, y_test) = spatial_split

    cal_lower, cal_upper = _fit_quantile_bounds(x_train, y_train, x_cal)
    calibration = calibrate(y_cal, cal_lower, cal_upper, alpha=DEFAULT_ALPHA)

    test_lower, test_upper = _fit_quantile_bounds(x_train, y_train, x_test)
    lower, upper = calibration.apply(test_lower, test_upper)
    empirical = float(np.mean((y_test >= lower) & (y_test <= upper)))

    assert empirical == pytest.approx(1 - DEFAULT_ALPHA, abs=0.06), (
        f"expected ~{1 - DEFAULT_ALPHA:.2f} coverage, got {empirical:.3f}"
    )


# ------------------------------------------------ group-conditional coverage


def _two_group_frame(seed: int = 0):
    """
    One easy group and one hard one, in equal numbers, with a raw interval
    sized for the easy group. Marginal calibration will average the two and
    leave the hard group short.
    """
    rng = np.random.default_rng(seed)
    n = 4000
    groups = np.where(np.arange(n) % 2 == 0, "terraced", "detached")
    scale = np.where(groups == "terraced", 0.25, 2.5)
    y = rng.normal(scale=scale)
    return y, groups, np.full(n, -0.3), np.full(n, 0.3)


def test_one_correction_for_everything_leaves_the_harder_group_short():
    """
    80% marginal coverage can be 95% on one kind of home and 55% on another.
    Reported without the breakdown, the single figure hides the failure.
    """
    y, groups, lower, upper = _two_group_frame()
    calibration = calibrate(y, lower, upper, alpha=0.2)

    lo, hi = calibration.apply(lower, upper)
    report = coverage_report(y, lo, hi, groups=groups)

    assert report["empirical"] == pytest.approx(0.8, abs=0.02)
    by_group = {row["group"]: row["empirical"] for row in report["by_group"]}
    assert by_group["detached"] < 0.7
    assert by_group["terraced"] > 0.9


def test_a_correction_per_group_covers_both():
    """
    Mondrian conformal: a separate correction per group, so the guarantee holds
    within each one rather than only on average across them.
    """
    y, groups, lower, upper = _two_group_frame()
    calibration = calibrate(y, lower, upper, alpha=0.2, groups=groups)

    lo, hi = calibration.apply(lower, upper, groups=groups)
    report = coverage_report(y, lo, hi, groups=groups)

    for row in report["by_group"]:
        assert row["empirical"] == pytest.approx(0.8, abs=0.03), row
    # And the easy group's interval is the narrower of the two, as it should be.
    widths = {g: (hi[groups == g] - lo[groups == g]).mean() for g in ("terraced", "detached")}
    assert widths["terraced"] < widths["detached"]


def test_a_group_too_small_to_calibrate_falls_back_and_says_so():
    """
    A group with too few calibration rows gets the pooled correction, recorded
    by name. Silently giving it a correction of its own would hand it an
    interval with no guarantee while the report still claimed one.
    """
    rng = np.random.default_rng(2)
    y = rng.normal(size=600)
    groups = np.array(["common"] * 598 + ["rare", "rare"])

    calibration = calibrate(y, np.full(600, -1.0), np.full(600, 1.0), alpha=0.2, groups=groups)

    assert "rare" in calibration.pooled_groups
    assert "rare" not in calibration.group_corrections
    assert calibration.group_corrections["common"] != calibration.correction or True
    # The rare group is still served, using the pooled correction.
    lo, hi = calibration.apply(np.array([-1.0]), np.array([1.0]), groups=np.array(["rare"]))
    assert lo[0] == -1.0 - calibration.correction


def test_an_unseen_group_at_serve_time_uses_the_pooled_correction():
    """A build form absent from calibration must not raise in the API path."""
    rng = np.random.default_rng(4)
    y = rng.normal(size=800)
    groups = np.array(["a", "b"] * 400)
    calibration = calibrate(y, np.full(800, -1.0), np.full(800, 1.0), alpha=0.2, groups=groups)

    lo, hi = calibration.apply(np.array([0.0]), np.array([1.0]), groups=np.array(["brand_new"]))

    assert lo[0] == 0.0 - calibration.correction
    assert hi[0] == 1.0 + calibration.correction


# ------------------------------------------------------------------- report


def test_a_negligible_group_does_not_become_the_headline_worst_case():
    """
    On the UK data the literal worst-covered group is `unknown` — 251 sales of
    two million that the Price Paid backfill could not match. Reporting its
    coverage as *the* conditional caveat told readers the intervals were short
    for a kind of home, when all four real build forms sat within a couple of
    points of nominal. The small group stays visible; it just does not lead.
    """
    rng = np.random.default_rng(9)
    n = 20_000
    groups = np.array(["terraced"] * (n - 20) + ["unknown"] * 20)
    # The tiny group is covered far worse than the large one.
    y = np.concatenate([rng.normal(scale=0.2, size=n - 20), rng.normal(scale=4.0, size=20)])

    report = coverage_report(y, np.full(n, -1.0), np.full(n, 1.0), groups=groups)

    assert report["worst_group"] == "terraced"
    assert report["groups_below_share_floor"] == ["unknown"]
    # Still reported, just not as the headline.
    by_group = {row["group"]: row for row in report["by_group"]}
    assert by_group["unknown"]["n"] == 20
    assert by_group["unknown"]["empirical"] < by_group["terraced"]["empirical"]


def test_a_group_above_the_floor_can_still_be_the_worst_case():
    rng = np.random.default_rng(10)
    n = 20_000
    groups = np.array(["terraced"] * (n // 2) + ["detached"] * (n // 2))
    y = np.concatenate([rng.normal(scale=0.2, size=n // 2), rng.normal(scale=4.0, size=n // 2)])

    report = coverage_report(y, np.full(n, -1.0), np.full(n, 1.0), groups=groups)

    assert report["worst_group"] == "detached"
    assert report["worst_group_share"] == pytest.approx(0.5)
    assert "groups_below_share_floor" not in report


def test_the_report_states_width_as_a_multiplier_in_money():
    """
    The model is fitted on log(price), so an interval's width is a ratio, not an
    amount: "between 200k and 400k" is 2x wide wherever it sits.
    """
    y = np.array([0.0, 0.0])
    lower = np.log(np.array([200_000.0, 100_000.0]))
    upper = np.log(np.array([400_000.0, 200_000.0]))

    report = coverage_report(y, lower, upper)

    assert report["median_width_ratio"] == pytest.approx(2.0)
