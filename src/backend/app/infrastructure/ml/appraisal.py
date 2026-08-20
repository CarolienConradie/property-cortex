"""
Appraise an asking price against what comparable properties actually sold for.

This is the piece that turns a database of *sold* prices into something usable
for a purchase decision. No open UK feed of properties currently for sale exists
(see docs/datasets/uk-for-sale-listings.md), so rather than pretend otherwise,
the engine is built to take an asking price from wherever the buyer found it —
a portal, an agent, a licensed feed later — and answer the only question that
matters: **is that a fair price for this kind of property, in this exact place?**

Two things make the answer defensible rather than a lookup:

  comparables   Real recorded sales at the same postcode and the same property
                type. Widened to the postcode sector, then the district, only
                when the tighter set is too thin — and the response always says
                which level it fell back to.
  ageing        A sale from 2021 is not evidence about 2026 without adjustment.
                Comparables are uplifted to today using the repeat-sales index,
                which is measured from properties against themselves rather than
                from a changing mix of what happened to sell.

The output is deliberately an interval and a count, not a single number. Twelve
comparables spanning £280k-£360k is a different statement from two comparables
at £310k, and collapsing both to "£320,000" would hide exactly the thing a buyer
needs to see.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Below this, a median is an anecdote. The search widens rather than reporting a
# confident-looking figure drawn from two sales.
MIN_COMPARABLES = 6

# Comparables older than this are dropped even after ageing: beyond roughly five
# years the property itself has usually changed (extensions, condition, a new
# kitchen), and no index adjustment can account for that.
MAX_COMPARABLE_AGE_YEARS = 5

# How far the asking price may sit from the comparable median before the verdict
# stops being "about right". These are bands for a human reader, not thresholds
# the scoring depends on.
FAIR_BAND = 0.10
STRONG_BAND = 0.20

UK_POSTCODE = re.compile(r"^([A-Z]{1,2}\d[A-Z\d]?)\s*(\d)([A-Z]{2})$", re.IGNORECASE)


@dataclass
class Comparables:
    """The evidence behind an appraisal, and how hard it was to find."""

    level: str
    n: int
    median: float | None = None
    lower_quartile: float | None = None
    upper_quartile: float | None = None
    oldest: date | None = None
    newest: date | None = None
    aged_from_median: float | None = None
    notes: list[str] = field(default_factory=list)


def split_postcode(postcode: str) -> tuple[str, str, str] | None:
    """
    Break a UK postcode into (outward, sector, full).

    'BN1 3AN' -> ('BN1', 'BN1 3', 'BN1 3AN'). Returns None if it does not parse,
    so a caller can reject the input rather than silently search nationwide.
    """
    cleaned = postcode.strip().upper()
    match = UK_POSTCODE.match(cleaned)
    if not match:
        return None
    outward, sector_digit, unit = match.groups()
    return outward, f"{outward} {sector_digit}", f"{outward} {sector_digit}{unit}"


def age_to_today(
    prices: pd.Series,
    sale_dates: pd.Series,
    annual_growth: float,
    today: date | None = None,
) -> pd.Series:
    """
    Restate historic prices in today's money using a compound annual rate.

    A flat rate rather than a monthly index on purpose: the repeat-sales index is
    noisy month to month, and applying that noise to individual comparables would
    dress up sampling error as precision. The rate is the median annual growth
    for the region, which is the most stable thing the index produces.
    """
    today = today or date.today()
    years = (pd.Timestamp(today) - pd.to_datetime(sale_dates)).dt.days / 365.25
    return prices.astype(float) * (1.0 + annual_growth) ** years


def find_comparables(
    sales: pd.DataFrame,
    postcode: str,
    property_type: str,
    annual_growth: float | None = None,
    today: date | None = None,
) -> Comparables:
    """
    Narrow to the tightest set of real sales that still says something.

    `sales` must carry postcode, property_type, market_value and valuation_date.
    The search starts at the exact postcode and widens only when forced, because
    a comparable two streets away is worth more than ten across the district.
    """
    parts = split_postcode(postcode)
    if parts is None:
        return Comparables(level="none", n=0, notes=[f"'{postcode}' is not a UK postcode."])
    outward, sector, full = parts

    today = today or date.today()
    frame = sales.copy()
    frame["valuation_date"] = pd.to_datetime(frame["valuation_date"])
    frame["postcode_norm"] = frame["postcode"].astype(str).str.upper().str.replace(" ", "")

    cutoff = pd.Timestamp(today) - pd.Timedelta(days=int(MAX_COMPARABLE_AGE_YEARS * 365.25))
    frame = frame[frame["valuation_date"] >= cutoff]
    same_type = frame[frame["property_type"].astype(str) == str(property_type)]

    sector_key = sector.replace(" ", "")
    attempts = [
        ("postcode", same_type[same_type["postcode_norm"] == full.replace(" ", "")]),
        ("postcode_sector", same_type[same_type["postcode_norm"].str.startswith(sector_key)]),
        ("postcode_district", same_type[same_type["postcode_norm"].str.startswith(outward)]),
        # Last resort: drop the type match rather than return nothing. Reported
        # as such, because comparing a flat to houses is a real weakening.
        ("postcode_district_any_type", frame[frame["postcode_norm"].str.startswith(outward)]),
    ]

    notes: list[str] = []
    for level, subset in attempts:
        if len(subset) >= MIN_COMPARABLES:
            return _summarise(subset, level, annual_growth, today, notes)
        if len(subset) > 0:
            notes.append(f"{len(subset)} at {level.replace('_', ' ')} — too few, widened.")

    # Nothing anywhere near. Better to say so than to reach for a national median.
    return Comparables(
        level="none",
        n=0,
        notes=[
            *notes,
            f"No sales within {MAX_COMPARABLE_AGE_YEARS} years near {full}. "
            "This postcode may be outside the sixteen districts loaded.",
        ],
    )


def _summarise(
    subset: pd.DataFrame,
    level: str,
    annual_growth: float | None,
    today: date,
    notes: list[str],
) -> Comparables:
    prices = subset["market_value"].astype(float)
    aged_median = None
    if annual_growth is not None:
        aged = age_to_today(prices, subset["valuation_date"], annual_growth, today)
        aged_median = float(aged.median())
        notes.append(
            f"Comparables restated in {today.year} money at "
            f"{annual_growth * 100:.1f}% a year, measured from repeat sales."
        )
    else:
        notes.append(
            "No repeat-sales growth rate available, so comparables are NOT age-adjusted "
            "and older sales will read low."
        )

    return Comparables(
        level=level,
        n=int(len(subset)),
        median=float(prices.median()),
        lower_quartile=float(prices.quantile(0.25)),
        upper_quartile=float(prices.quantile(0.75)),
        oldest=subset["valuation_date"].min().date(),
        newest=subset["valuation_date"].max().date(),
        aged_from_median=aged_median,
        notes=notes,
    )


def verdict(asking_price: float, benchmark: float | None) -> dict[str, Any]:
    """Where the asking price sits against the comparable benchmark."""
    if not benchmark or not np.isfinite(benchmark) or benchmark <= 0:
        return {
            "label": "no_benchmark",
            "summary": "Not enough comparable sales to judge this price.",
            "difference_pct": None,
        }

    difference = asking_price / benchmark - 1.0
    if difference <= -STRONG_BAND:
        label, summary = "well_below", "Well below what comparable properties fetched."
    elif difference <= -FAIR_BAND:
        label, summary = "below", "Below comparable sales."
    elif difference < FAIR_BAND:
        label, summary = "about_right", "In line with comparable sales."
    elif difference < STRONG_BAND:
        label, summary = "above", "Above comparable sales."
    else:
        label, summary = "well_above", "Well above what comparable properties fetched."

    return {
        "label": label,
        "summary": summary,
        "difference_pct": round(float(difference) * 100, 1),
    }


__all__ = [
    "MAX_COMPARABLE_AGE_YEARS",
    "MIN_COMPARABLES",
    "Comparables",
    "age_to_today",
    "find_comparables",
    "split_postcode",
    "verdict",
]
