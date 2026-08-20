"""
Preference-based property scoring.

Everything else in this project answers "what is this worth?". This answers the
question the project actually exists for: **"which of these should I buy, given
what I care about?"** — and the answer is different for every person, so the
weights belong to the user rather than to the model.

Three things are combined, and they are deliberately kept separate so a reader
can see which part of a score came from where:

  value      Is it cheap for what it is? The fair-value model's estimate against
             the asking or roll price. This is the only component that uses the
             predictive model at all.
  fit        Does it match stated preferences — near a beach, near a school,
             big enough, low flood risk? Pure geometry over stored features.
             A feature the model ignores can still matter enormously here.
  growth     Has the area appreciated? Repeat-sales only, and ABSENT rather than
             zero where it cannot be measured.

The scoring is intentionally transparent: no learned ranker, no black box. Every
property carries a breakdown of why it scored what it did, because a
recommendation you cannot interrogate is not much use for a decision this large.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Preferences expressed as "closer is better" distances, mapped to the feature
# that measures them. Adding an amenity category here makes it preferable
# without any change to the scoring itself.
PROXIMITY_FEATURES = {
    "beach": "dist_beach_m",
    "school": "dist_education_m",
    "hospital": "dist_health_m",
    "shops": "dist_retail_m",
    "restaurants": "dist_food_m",
    "parks": "dist_recreation_m",
    "station": "dist_rail_m",
    "transport": "dist_transport_m",
    "coast": "dist_coast_m",
    "nature": "dist_nature_m",
    "viewpoint": "dist_viewpoint_m",
    "waterfront": "dist_waterfront_m",
    "community": "dist_community_m",
    "safety_services": "dist_safety_m",
    "banking": "dist_finance_m",
}

# Beyond this, "far" stops being meaningfully worse — 30km and 60km from a
# school are both simply "not near a school", and without a cap a single remote
# farm would flatten the scale for everything else.
DISTANCE_CAP_M = 20_000

# Where the value score saturates. 1.5 = "a third below what the area fetches".
# Everything at or beyond this ties at the top and the fit score breaks the tie,
# which is what someone shopping actually wants — among the good deals, show me
# the one nearest the beach.
VALUE_RATIO_CAP = 1.5

# Where a discount stops being a discount. Below half the local benchmark for the
# same property type, a public price is almost never an opportunity: it is a
# short-lease flat, a transfer between relatives, a part-share, or a data error.
# Flagged, and excluded from the ranking unless explicitly asked for, because
# leaving them in means the entire top of every shortlist is artifacts.
IMPLAUSIBLE_RATIO = 2.0


@dataclass
class Preferences:
    """
    What one person wants. Every weight is 0-1; 0 means "do not care".

    proximity  e.g. {"beach": 1.0, "school": 0.5} — closer scores higher
    min/max    hard filters, applied before scoring
    weights    relative importance of the three components
    """

    proximity: dict[str, float] = field(default_factory=dict)
    min_size_sq_m: float | None = None
    max_price: float | None = None
    min_price: float | None = None
    property_types: list[str] | None = None
    regions: list[str] | None = None

    value_weight: float = 1.0
    fit_weight: float = 1.0
    growth_weight: float = 1.0

    def active_proximity(self) -> dict[str, float]:
        return {k: w for k, w in self.proximity.items() if w and w > 0}


def _normalise(series: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """
    Scale to 0-1 across the candidate set.

    Deliberately relative: "good" means good *among the properties you are
    choosing between*, which is the only comparison a shortlist needs.
    """
    values = series.astype(float)
    finite = values.replace([np.inf, -np.inf], np.nan)
    low, high = finite.min(), finite.max()
    if not np.isfinite(low) or not np.isfinite(high) or high == low:
        return pd.Series(0.5, index=series.index)
    scaled = (finite - low) / (high - low)
    scaled = scaled.fillna(0.5)
    return scaled if higher_is_better else 1.0 - scaled


def apply_filters(df: pd.DataFrame, prefs: Preferences) -> pd.DataFrame:
    """Hard constraints, applied before scoring so they are never traded away."""
    out = df
    if prefs.min_size_sq_m is not None and "erf_size_sq_m" in out:
        out = out[out["erf_size_sq_m"].fillna(0) >= prefs.min_size_sq_m]
    if prefs.max_price is not None:
        out = out[out["market_value"] <= prefs.max_price]
    if prefs.min_price is not None:
        out = out[out["market_value"] >= prefs.min_price]
    if prefs.property_types:
        out = out[out["property_type"].astype(str).isin(prefs.property_types)]
    if prefs.regions:
        wanted = {r.lower() for r in prefs.regions}
        out = out[out["municipality"].astype(str).str.lower().isin(wanted)]
    return out.reset_index(drop=True)


def score_fit(df: pd.DataFrame, prefs: Preferences) -> tuple[pd.Series, pd.DataFrame]:
    """
    How well each property matches the stated preferences.

    Returns the score and a per-preference breakdown, so a listing can explain
    "it ranked here because it is 300m from a beach but 8km from a station".
    """
    active = prefs.active_proximity()
    if not active:
        return pd.Series(0.5, index=df.index), pd.DataFrame(index=df.index)

    parts, weights = {}, {}
    for name, weight in active.items():
        column = PROXIMITY_FEATURES.get(name)
        if not column or column not in df.columns:
            logger.debug("preference '%s' has no matching feature, ignored", name)
            continue
        capped = df[column].astype(float).clip(upper=DISTANCE_CAP_M)
        parts[name] = _normalise(capped, higher_is_better=False)
        weights[name] = weight

    if not parts:
        return pd.Series(0.5, index=df.index), pd.DataFrame(index=df.index)

    breakdown = pd.DataFrame(parts, index=df.index)
    total = sum(weights.values())
    weighted = sum(breakdown[name] * w for name, w in weights.items()) / total
    return weighted, breakdown


def score_value(df: pd.DataFrame) -> pd.Series:
    """
    How cheap a property is relative to the model's estimate for it.

    Requires `predicted_value`; without it every property scores neutral rather
    than the caller silently ranking on the other two components alone.
    """
    if "predicted_value" not in df.columns or df["predicted_value"].isna().all():
        return pd.Series(0.5, index=df.index)
    ratio = df["predicted_value"].astype(float) / df["market_value"].astype(float)
    # A ratio above 1 means the estimate exceeds the price.
    #
    # The clip is deliberately tight. A property listed at a quarter of what its
    # neighbours fetch is almost never a bargain — it is a nominal municipal
    # entry, a transfer between family, or a plain data error, and an earlier
    # [0.25, 4.0] band let exactly those top every ranking. Capping at
    # VALUE_RATIO_CAP means everything genuinely under-priced ties at the top and
    # the fit score breaks the tie, which is the behaviour someone shopping
    # actually wants. `flag_suspicious_value` reports the ones beyond the cap
    # rather than hiding them.
    return _normalise(ratio.clip(1 / VALUE_RATIO_CAP, VALUE_RATIO_CAP), higher_is_better=True)


def flag_suspicious_value(df: pd.DataFrame) -> pd.Series:
    """True where the price is so far below local prices that it is likely wrong."""
    if "predicted_value" not in df.columns:
        return pd.Series(False, index=df.index)
    ratio = df["predicted_value"].astype(float) / df["market_value"].astype(float)
    return (ratio > IMPLAUSIBLE_RATIO).fillna(False)


def recommend(
    df: pd.DataFrame,
    prefs: Preferences,
    growth_by_region: dict[str, float] | None = None,
    limit: int = 25,
    include_implausible: bool = False,
) -> pd.DataFrame:
    """
    Rank properties against one person's preferences.

    `growth_by_region` is optional and may be empty — where growth cannot be
    measured (South Africa, which has one valuation per property) the component
    is dropped from the weighting entirely rather than contributing a zero,
    because a zero would silently penalise every property in that country.
    """
    candidates = apply_filters(df, prefs)
    if candidates.empty:
        return candidates.assign(score=[])

    if not include_implausible:
        candidates = candidates[~flag_suspicious_value(candidates)].reset_index(drop=True)
        if candidates.empty:
            return candidates.assign(score=[])

    fit, breakdown = score_fit(candidates, prefs)
    value = score_value(candidates)

    components = {"fit": (fit, prefs.fit_weight), "value": (value, prefs.value_weight)}

    growth_available = bool(growth_by_region)
    if growth_available:
        mapped = (
            candidates["municipality"].astype(str).str.lower().map(growth_by_region).astype(float)
        )
        if mapped.notna().any():
            components["growth"] = (_normalise(mapped, True), prefs.growth_weight)
        else:
            growth_available = False

    total_weight = sum(w for _, w in components.values()) or 1.0
    score = sum(series * weight for series, weight in components.values()) / total_weight

    result = candidates.copy()
    result["score"] = score.round(4)
    result["value_suspicious"] = flag_suspicious_value(candidates)
    for name, (series, _) in components.items():
        result[f"score_{name}"] = series.round(4)
    if not growth_available:
        # Explicitly absent, so a caller cannot mistake "not measurable" for
        # "measured as zero growth".
        result["score_growth"] = np.nan
        result["growth_available"] = False
    else:
        result["growth_available"] = True

    for name in breakdown.columns:
        result[f"fit_{name}"] = breakdown[name].round(3)

    return result.sort_values("score", ascending=False).head(limit).reset_index(drop=True)


def explain(row: pd.Series, prefs: Preferences) -> dict[str, Any]:
    """Plain description of why one property ranked where it did."""
    reasons = []
    for name in prefs.active_proximity():
        column = PROXIMITY_FEATURES.get(name)
        if column and column in row and pd.notna(row[column]):
            metres = float(row[column])
            distance = f"{metres / 1000:.1f} km" if metres >= 1000 else f"{metres:.0f} m"
            reasons.append({"preference": name, "distance": distance, "metres": round(metres)})

    return {
        "score": float(row["score"]),
        "components": {
            "value": float(row.get("score_value", float("nan"))),
            "fit": float(row.get("score_fit", float("nan"))),
            "growth": (float(row["score_growth"]) if pd.notna(row.get("score_growth")) else None),
        },
        "growth_available": bool(row.get("growth_available", False)),
        "value_suspicious": bool(row.get("value_suspicious", False)),
        "proximity": reasons,
    }


__all__ = [
    "Preferences",
    "apply_filters",
    "explain",
    "IMPLAUSIBLE_RATIO",
    "flag_suspicious_value",
    "recommend",
    "score_fit",
    "score_value",
]
