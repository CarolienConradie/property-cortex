"""
How old the served model is, and what its age is measured to cost.

The temporal evaluation showed that this model does not degrade gracefully in
the usual sense — its R² barely moves — but drifts **low**, by roughly whatever
the market rose since it was fitted. `sale_year` is a feature and a
gradient-boosted tree cannot split past the largest value it trained on, so
every prediction for a year after training is answered as though it were the
last year of training. Measured on the sixteen districts:

    +1 year   -2.5%      +4 years  -20.7%
    +2 years  -6.5%      +5 years  -19.7%
    +3 years  -13.2%     +7 years  -21.7%

That curve is the evidence for a retraining cadence, so the cadence is read
from it rather than guessed: the drift passes 5% somewhere between the first
and second year, which makes this an annual model.

**Why 5%.** The served interval is conformally calibrated for 80% coverage
around the point estimate. A systematic bias shifts the whole band, so drift
eats the calibration it took a spatial holdout to earn. Five per cent is where
that starts to matter against an interval whose median width is 3.0x.

Age is measured against the **data**, not the fit. A model refitted today on
data ending in 2024 is two years stale in the way that matters, and would
otherwise report itself as new.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

# The drift this project is willing to carry before the model should be rebuilt.
# See the module docstring: it is set against the calibrated interval, not picked
# for roundness.
MAX_ACCEPTABLE_BIAS = 0.05

DAYS_PER_YEAR = 365.25


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def years_of_drift(data_through: int | None, now: date) -> float | None:
    """
    How far past its training data the model is being asked to predict.

    `data_through` is the latest sale year the model was fitted on. A model
    trained on data ending in 2024 and asked about 2026 is two years out,
    whatever date the fit happened on.
    """
    if data_through is None:
        return None
    return max(0.0, now.year - data_through)


def expected_bias(years: float | None, curve: list[dict] | None) -> float | None:
    """
    The measured drift at this age, interpolated from the temporal evaluation.

    Linear between measured points and flat past the last one, because the curve
    plateaus after year four and extrapolating a trend it does not have would
    overstate the drift rather than understate it. Returns None when the report
    carried no horizon section — an unmeasured guess is worse than silence.
    """
    if years is None or not curve:
        return None
    points = sorted(
        ((float(row["years_ahead"]), float(row["median_bias"])) for row in curve),
        key=lambda point: point[0],
    )
    if not points:
        return None
    if years <= points[0][0]:
        # Below the first measured horizon, scale linearly from no drift at zero.
        first_years, first_bias = points[0]
        return first_bias * (years / first_years) if first_years else first_bias
    for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
        if years <= x1:
            span = x1 - x0
            return y0 + (y1 - y0) * ((years - x0) / span) if span else y1
    return points[-1][1]


def describe(
    trained_at: str | None,
    data_through: int | None,
    curve: list[dict] | None,
    now: date | None = None,
    threshold: float = MAX_ACCEPTABLE_BIAS,
) -> dict:
    """
    What the API reports beside every prediction.

    `stale` is only ever True on a measurement: without a horizon curve there is
    no basis for the claim, and the response says `unknown` rather than guessing
    in either direction.
    """
    today = now or datetime.now(UTC).date()
    fitted = _parse(trained_at)
    years = years_of_drift(data_through, today)
    bias = expected_bias(years, curve)

    report: dict = {
        "trained_at": trained_at,
        "age_days": (today - fitted.date()).days if fitted else None,
        "data_through": data_through,
        "years_past_training_data": years,
        # Negative: the drift runs low, because prices rose and the model cannot
        # answer for a year it never saw.
        "expected_bias": round(bias, 4) if bias is not None else None,
        "max_acceptable_bias": threshold,
    }
    if bias is None:
        report["stale"] = None
        report["staleness_note"] = (
            "This model carries no temporal evaluation, so nothing here measures "
            "how far it has drifted. Run scripts/measure_temporal_evaluation.py."
        )
        return report

    report["stale"] = abs(bias) > threshold
    report["staleness_note"] = (
        f"Fitted on sales through {data_through}. Predicting "
        f"{years:.0f} year(s) past that, the temporal evaluation measures a "
        f"{abs(bias) * 100:.0f}% downward drift — the model answers as though it "
        f"were still {data_through}, because sale_year cannot extrapolate."
        if report["stale"]
        else (
            f"Fitted on sales through {data_through}. The measured drift at this "
            f"age is {abs(bias) * 100:.0f}%, within the {threshold * 100:.0f}% "
            f"this project carries before rebuilding."
        )
    )
    return report
