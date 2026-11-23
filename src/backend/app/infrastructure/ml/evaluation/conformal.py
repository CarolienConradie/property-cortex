"""
Prediction intervals with a coverage guarantee, calibrated across space.

The intervals this replaces came from two LightGBM quantile models fitted at the
10th and 90th percentiles. Quantile regression estimates a conditional quantile;
it does not promise that 80% of future prices will land inside the band, and on
this data it did not deliver one. The published UK evaluation measured **64%
coverage at a nominal 80%** (`data/models/evaluation_report_GB.json`,
`prediction_intervals`), and the application said so in a footnote rather than
fixing it.

Conformalized quantile regression (Romano, Patterson & Candes, 2019) keeps those
quantile models — they carry the *shape* of the uncertainty, wide where the
market is thin and narrow on a street of identical terraces — and corrects their
width by a single constant learned from held-out data:

    score_i = max(lower(x_i) - y_i,  y_i - upper(x_i))
    q       = the ceil((n+1)(1-alpha))/n quantile of those scores
    interval(x) = [lower(x) - q,  upper(x) + q]

If the calibration rows are exchangeable with the rows being predicted, this
covers the truth with probability at least 1 - alpha. Finite-sample, and with no
assumption about the model: the guarantee holds for a badly fitted quantile pair
as readily as a good one, which is precisely why it is worth having here.

**Exchangeability is the whole difficulty, and it is spatial.** Calibrate on rows
from neighbourhoods the model trained on and the correction is fitted to
residuals far smaller than the ones an unseen neighbourhood produces: the
interval under-covers, and it under-covers while carrying a guarantee it has not
earned. That is the same train/test mismatch the model card records for the
nearest-neighbour price feature, moved into the uncertainty estimate. So
calibration rows must come from whole H3 blocks held out of training, the way
`spatial_block_kfold` holds out test blocks. `conformal_intervals` in `harness`
arranges that; `tests/test_conformal.py` demonstrates both outcomes.

One marginal number can still hide a lot. 80% overall is consistent with 95% on
terraced houses and 55% on detached ones, so a correction can also be computed
per group — Mondrian conformal prediction — which makes the guarantee hold
*within* each group. Groups must be readable from the features, never from the
price: `build_form` qualifies, the sale price does not.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

import numpy as np

logger = logging.getLogger(__name__)

# 80% intervals, matching LOWER_QUANTILE/UPPER_QUANTILE in ml/serving and the
# `nominal` figure the evaluation artifact has always reported.
DEFAULT_ALPHA = 0.2

# A group needs enough calibration rows for its own correction to mean anything.
# `required_calibration_rows` is the hard floor below which the quantile does not
# exist at all; this is the practical floor, because a correction taken from the
# single largest of six scores is noise wearing a guarantee.
MIN_GROUP_ROWS = 200

# A group has to hold at least this share of the rows before its coverage is
# promoted to the report's headline `worst_group`. Below it the figure is a
# fact about a rounding error rather than about the model, and leading with it
# misdescribes the intervals — see `coverage_report`.
MIN_WORST_GROUP_SHARE = 0.01


class InsufficientCalibrationError(RuntimeError):
    """
    Raised when a calibration set is too small for the level requested.

    Deliberately an error and not a fallback. With n calibration rows the
    guarantee needs the ceil((n+1)(1-alpha))-th smallest score, and when that
    index exceeds n the quantile lies beyond the largest score observed. The
    largest score is the obvious thing to return and it is wrong: it would be an
    interval with no coverage guarantee, indistinguishable in the response from
    one that has it.
    """


def required_calibration_rows(alpha: float = DEFAULT_ALPHA) -> int:
    """
    The smallest calibration set for which the conformal quantile exists.

    Computed rather than written as 1/alpha - 1, because alpha is a float and
    the ceiling of a value that should be an integer is exactly where that
    identity goes wrong.
    """
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must be in (0, 1), got {alpha}")
    n = 1
    while math.ceil((n + 1) * (1 - alpha)) > n:
        n += 1
    return n


def conformity_scores(y: np.ndarray, lower: np.ndarray, upper: np.ndarray) -> np.ndarray:
    """
    The CQR score: how far outside the raw interval each observation fell.

    Positive when the interval missed, negative by the margin to the nearer bound
    when it covered. Both signs matter — the negative ones are what allow an
    over-wide interval to be tightened instead of only ever widened.
    """
    y, lower, upper = np.asarray(y, float), np.asarray(lower, float), np.asarray(upper, float)
    if not (y.shape == lower.shape == upper.shape):
        raise ValueError(
            f"y, lower and upper must align; got {y.shape}, {lower.shape}, {upper.shape}"
        )
    return np.maximum(lower - y, y - upper)


def conformal_correction(scores: np.ndarray, alpha: float = DEFAULT_ALPHA) -> float:
    """
    The finite-sample quantile of the scores that the guarantee is stated over.

    The guarantee is stated over an **order statistic**, not an interpolated
    quantile: the k-th smallest of the n scores, with k = ceil((n+1)(1-alpha)).
    That (n+1) is what pays for the unseen test point, and it is the detail the
    coverage depends on entirely — the plain (1-alpha) quantile is smaller and
    forfeits the guarantee.

    Taken as an order statistic rather than through `np.quantile(..., "higher")`,
    which indexes on a virtual position over n-1 intervals and lands one rank
    out: at n=10 and alpha=0.2 it returns the 10th smallest score where the
    guarantee asks for the 9th. Wider than necessary, so it would have hidden
    rather than broken the coverage figure — the kind of error a calibration
    number cannot show on its own.
    """
    scores = np.asarray(scores, float)
    scores = scores[np.isfinite(scores)]
    n = scores.size
    needed = required_calibration_rows(alpha)
    if n < needed:
        raise InsufficientCalibrationError(
            f"a {1 - alpha:.0%} interval needs at least {needed} calibration rows, got {n}"
        )
    k = math.ceil((n + 1) * (1 - alpha))
    # Partition, not sort: this runs on millions of out-of-fold scores.
    return float(np.partition(scores, k - 1)[k - 1])


@dataclass(frozen=True)
class Calibration:
    """
    A fitted correction, ready to apply to any raw quantile pair.

    Small and picklable on purpose: it travels inside the served model artifact
    beside the quantile estimators, so the interval the API returns is the one
    the evaluation measured.
    """

    alpha: float
    correction: float
    n: int
    group_corrections: dict[str, float] = field(default_factory=dict)
    group_counts: dict[str, int] = field(default_factory=dict)
    # Groups that were present but too small to calibrate on their own, and so
    # are served the pooled correction. Named, because the report must be able
    # to say which parts of the data its per-group guarantee does not cover.
    pooled_groups: tuple[str, ...] = ()

    @property
    def nominal_coverage(self) -> float:
        return 1.0 - self.alpha

    def correction_for(self, group: str | None) -> float:
        """The group's own correction, or the pooled one if it has none."""
        if group is None:
            return self.correction
        return self.group_corrections.get(str(group), self.correction)

    def apply(
        self,
        lower: np.ndarray,
        upper: np.ndarray,
        groups: np.ndarray | None = None,
    ) -> tuple[np.ndarray, np.ndarray]:
        """
        Widen (or tighten) raw quantile predictions into calibrated bounds.

        An unseen group falls back to the pooled correction rather than raising:
        a build form that never appeared in calibration is a thin guarantee, not
        a reason to refuse a prediction the rest of the model can make.
        """
        lower = np.asarray(lower, float)
        upper = np.asarray(upper, float)
        if lower.shape != upper.shape:
            raise ValueError(f"lower and upper must align; got {lower.shape}, {upper.shape}")

        if groups is None or not self.group_corrections:
            q = np.full(lower.shape, self.correction)
        else:
            q = np.array(
                [self.correction_for(g) for g in np.asarray(groups).ravel()], dtype=float
            ).reshape(lower.shape)

        low, high = lower - q, upper + q
        # Quantile regression fits each bound independently, so `upper` can
        # arrive below `lower`; a negative correction can also cross a narrow
        # interval. Either way the served bounds have to stay ordered, and the
        # honest degenerate case is a point estimate, not an inverted range.
        return np.minimum(low, high), np.maximum(low, high)


def calibrate(
    y: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
    alpha: float = DEFAULT_ALPHA,
    groups: np.ndarray | None = None,
    min_group_rows: int = MIN_GROUP_ROWS,
) -> Calibration:
    """
    Learn the correction from held-out rows.

    `y`, `lower` and `upper` must come from rows the model did not train on, and
    for spatially autocorrelated data from *blocks* it did not train on — see the
    module docstring. Nothing here can check that; `conformal_intervals` in the
    harness is what arranges it.

    Passing `groups` additionally fits a correction per group (Mondrian), which
    turns a marginal guarantee into a per-group one wherever a group has enough
    rows to support it.
    """
    scores = conformity_scores(y, lower, upper)
    pooled = conformal_correction(scores, alpha=alpha)

    group_corrections: dict[str, float] = {}
    group_counts: dict[str, int] = {}
    too_small: list[str] = []

    if groups is not None:
        labels = np.asarray(groups).ravel().astype(str)
        if labels.size != scores.size:
            raise ValueError(f"groups must align with y; got {labels.size} and {scores.size}")
        floor = max(min_group_rows, required_calibration_rows(alpha))
        for label in np.unique(labels):
            subset = scores[labels == label]
            group_counts[str(label)] = int(subset.size)
            if subset.size < floor:
                too_small.append(str(label))
                continue
            group_corrections[str(label)] = conformal_correction(subset, alpha=alpha)
        if too_small:
            logger.info(
                "pooled correction used for %d group(s) under %d rows: %s",
                len(too_small),
                floor,
                ", ".join(sorted(too_small)),
            )

    return Calibration(
        alpha=float(alpha),
        correction=pooled,
        n=int(scores.size),
        group_corrections=group_corrections,
        group_counts=group_counts,
        pooled_groups=tuple(sorted(too_small)),
    )


def coverage_report(
    y: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
    groups: np.ndarray | None = None,
    alpha: float = DEFAULT_ALPHA,
    min_group_share: float = MIN_WORST_GROUP_SHARE,
) -> dict:
    """
    Measured coverage and width, overall and per group.

    Width is reported as a ratio because the model is fitted on log(price): an
    interval is "2.1x wide", which means the same thing at 100,000 and at a
    million, where a pounds-wide figure would not. The per-group breakdown is
    always included when groups are given, for marginal calibration too — a
    single 80% figure that hides a 55% group is the failure this function exists
    to surface.
    """
    y = np.asarray(y, float)
    lower = np.asarray(lower, float)
    upper = np.asarray(upper, float)
    covered = (y >= lower) & (y <= upper)
    width_ratio = np.exp(upper - lower)

    report: dict = {
        "nominal": round(1.0 - alpha, 4),
        "empirical": round(float(np.mean(covered)), 4),
        "median_width_ratio": round(float(np.median(width_ratio)), 3),
        "n": int(y.size),
    }

    if groups is not None:
        labels = np.asarray(groups).ravel().astype(str)
        report["by_group"] = [
            {
                "group": str(label),
                "n": int(np.count_nonzero(mask)),
                "share": round(float(np.count_nonzero(mask) / labels.size), 5),
                "empirical": round(float(np.mean(covered[mask])), 4),
                "median_width_ratio": round(float(np.median(width_ratio[mask])), 3),
            }
            for label in np.unique(labels)
            for mask in [labels == label]
        ]
        # The gap a marginal figure hides, as one number — but taken from the
        # groups big enough for it to mean something. On the UK data the
        # literal worst group is `unknown`, 251 sales of two million that the
        # Price Paid backfill could not match: leading with its 76% implies a
        # coverage problem the four real build forms, all within about a point
        # of nominal, do not have.
        # Every group stays in `by_group`, including the small ones.
        considered = [row for row in report["by_group"] if row["share"] >= min_group_share]
        if considered:
            worst = min(considered, key=lambda row: row["empirical"])
            report["worst_group"] = worst["group"]
            report["worst_group_coverage"] = worst["empirical"]
            report["worst_group_share"] = worst["share"]
        # Named so a reader can see what was set aside and go look at it.
        omitted = [row["group"] for row in report["by_group"] if row["share"] < min_group_share]
        if omitted:
            report["groups_below_share_floor"] = sorted(omitted)

    return report
