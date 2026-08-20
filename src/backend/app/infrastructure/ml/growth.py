"""
Price growth from repeat sales.

"How much has this area appreciated?" is usually answered by comparing median
prices across years, which conflates real appreciation with a change in what
happened to sell. If a district builds 300 new flats one year, its median falls
without a single property losing value.

A repeat-sales index avoids that by comparing each property **against itself**:
only addresses that sold at least twice contribute, and each contributes the
ratio between consecutive sales. It is the method behind Case-Shiller and the UK
HPI, and it is available here only because UK properties are keyed by address —
161,916 of them have sold more than once since 1995.

South Africa cannot support this at all. We hold one valuation roll year per
municipality, so no property has two observations and no growth figure can be
produced. `growth_for_country` returns an explicit unavailable result there
rather than a number, because inventing one would be worse than showing nothing.
"""

import logging
import time
from dataclasses import dataclass, field

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# An address needs two sales far enough apart that the gap reflects the market
# rather than a resale, refurbishment flip, or correction of a mis-recorded price.
MIN_MONTHS_BETWEEN_SALES = 12

# Pairs implying an implausible annual move are excluded: they are typically a
# part-share transfer, a data error, or a property materially altered between
# sales. Repeat-sales indices conventionally trim these.
MAX_ANNUAL_GROWTH = 0.60
MIN_ANNUAL_GROWTH = -0.40

# A handful of pairs is not a growth rate. South Africa produced exactly ONE
# pair — a single property carrying two valuations, almost certainly the same
# parcel appearing in two municipal rolls — and that alone yielded an apparent
# "20.4% annual growth" for the whole country. Requiring a floor stops one
# accidental duplicate from being presented as a market trend.
MIN_PAIRS_FOR_INDEX = 500
MIN_PAIRS_PER_REGION = 100

REPEAT_SALES_QUERY = text(
    """
    SELECT
        p.id                AS property_id,
        lower(v.category)   AS region,
        p.property_type,
        v.valuation_date    AS sale_date,
        v.market_value      AS price
    FROM properties p
    JOIN property_valuations v ON v.property_id = p.id
    WHERE p.country_code = :country
      AND v.source LIKE :source_pattern
      AND v.market_value > 0
    ORDER BY p.id, v.valuation_date
    """
)


@dataclass
class GrowthResult:
    country: str
    available: bool
    reason: str | None = None
    pairs: int = 0
    index: pd.DataFrame | None = None
    by_region: pd.DataFrame | None = None
    by_property_type: pd.DataFrame | None = None
    notes: list[str] = field(default_factory=list)


def _build_pairs(df: pd.DataFrame) -> pd.DataFrame:
    """Consecutive sale pairs at the same address."""
    df = df.sort_values(["property_id", "sale_date"])
    grouped = df.groupby("property_id")

    pairs = pd.DataFrame(
        {
            "region": df["region"],
            "property_type": df["property_type"],
            "prev_date": grouped["sale_date"].shift(1),
            "prev_price": grouped["price"].shift(1),
            "sale_date": df["sale_date"],
            "price": df["price"],
        }
    ).dropna(subset=["prev_date", "prev_price"])

    pairs["months"] = ((pairs["sale_date"] - pairs["prev_date"]).dt.days / 30.44).round(1)
    pairs = pairs[pairs["months"] >= MIN_MONTHS_BETWEEN_SALES]

    years = pairs["months"] / 12.0
    pairs["annual_growth"] = (pairs["price"].astype(float) / pairs["prev_price"].astype(float)) ** (
        1.0 / years
    ) - 1.0

    trimmed = pairs[pairs["annual_growth"].between(MIN_ANNUAL_GROWTH, MAX_ANNUAL_GROWTH)]
    return trimmed


def growth_for_country(db: Session, country: str = "GB") -> GrowthResult:
    """
    Measure appreciation from repeat sales, or explain why it cannot be measured.
    """
    from app.infrastructure.ml.evaluation.harness import COUNTRY_SOURCES

    if country not in COUNTRY_SOURCES:
        return GrowthResult(country, False, reason=f"unknown country '{country}'")

    df = pd.read_sql(
        REPEAT_SALES_QUERY,
        db.bind,
        params={"country": country, "source_pattern": COUNTRY_SOURCES[country]},
    )
    if df.empty:
        return GrowthResult(country, False, reason="no price observations")

    df["sale_date"] = pd.to_datetime(df["sale_date"])
    df["price"] = df["price"].astype(float)

    observations_per_property = df.groupby("property_id").size()
    repeat_addresses = int((observations_per_property > 1).sum())
    if repeat_addresses == 0:
        return GrowthResult(
            country,
            False,
            reason=(
                "no property has more than one recorded price. This country's source "
                "publishes a single valuation per property, so appreciation cannot be "
                "measured from it at any level of effort — it is a property of the data, "
                "not of the method."
            ),
        )

    pairs = _build_pairs(df)
    if len(pairs) < MIN_PAIRS_FOR_INDEX:
        return GrowthResult(
            country,
            False,
            pairs=len(pairs),
            reason=(
                f"only {len(pairs)} usable sale pairs, below the {MIN_PAIRS_FOR_INDEX} needed "
                "for an index. This source publishes essentially one valuation per property, "
                "so appreciation cannot be measured from it — any figure derived from a "
                "handful of pairs would describe those pairs, not the market."
            ),
        )

    pairs["year"] = pairs["sale_date"].dt.year

    index = (
        pairs.groupby("year")
        .agg(
            pairs=("annual_growth", "size"),
            median_annual_growth=("annual_growth", "median"),
            mean_annual_growth=("annual_growth", "mean"),
        )
        .reset_index()
        .round(4)
    )

    # Regions with too few pairs are dropped rather than shown with a noisy
    # figure that looks as authoritative as a well-supported one.
    region_counts = pairs.groupby("region")["annual_growth"].size()
    thin = region_counts[region_counts < MIN_PAIRS_PER_REGION].index.tolist()
    if thin:
        pairs = pairs[~pairs["region"].isin(thin)]

    by_region = (
        pairs.groupby("region")
        .agg(
            pairs=("annual_growth", "size"),
            median_annual_growth=("annual_growth", "median"),
            median_hold_years=("months", lambda s: round(s.median() / 12, 1)),
        )
        .sort_values("median_annual_growth", ascending=False)
        .reset_index()
        .round(4)
    )

    by_type = (
        pairs.groupby("property_type", observed=True)
        .agg(
            pairs=("annual_growth", "size"),
            median_annual_growth=("annual_growth", "median"),
        )
        .sort_values("median_annual_growth", ascending=False)
        .reset_index()
        .round(4)
    )

    notes = [
        f"{repeat_addresses:,} addresses sold more than once",
        f"{len(pairs):,} sale pairs after filtering to gaps of {MIN_MONTHS_BETWEEN_SALES}+ months",
        f"annual growth trimmed to [{MIN_ANNUAL_GROWTH:.0%}, {MAX_ANNUAL_GROWTH:.0%}]",
        "each pair compares one property against itself, so this is not affected by "
        "changes in the mix of what sold",
    ]
    if thin:
        notes.append(f"{len(thin)} region(s) dropped for having under {MIN_PAIRS_PER_REGION} pairs")

    logger.info("%s: %d repeat-sale pairs across %d regions", country, len(pairs), len(by_region))
    return GrowthResult(
        country=country,
        available=True,
        pairs=len(pairs),
        index=index,
        by_region=by_region,
        by_property_type=by_type,
        notes=notes,
    )


# The repeat-sales index is a full pass over every sale — 2.4m rows for the UK,
# and roughly 39 seconds. It changes only when data is reloaded, so recomputing it
# per request made the recommender unusable. Cached in-process with a TTL rather
# than memoised forever, so a reload is picked up without a restart.
_GROWTH_CACHE: dict[str, tuple[float, dict[str, float]]] = {}
GROWTH_CACHE_TTL_SECONDS = 3600.0


def growth_by_region_lookup(db: Session, country: str = "GB") -> dict[str, float]:
    """
    Median annual growth per region, for the recommender to score against.

    Cached for GROWTH_CACHE_TTL_SECONDS; call `clear_growth_cache()` after an
    ingest to force a recompute.

    Returns an empty mapping where growth cannot be measured, so callers show
    "unavailable" rather than a fabricated zero.
    """
    cached = _GROWTH_CACHE.get(country)
    if cached is not None and (time.monotonic() - cached[0]) < GROWTH_CACHE_TTL_SECONDS:
        return cached[1]

    result = growth_for_country(db, country)
    if not result.available or result.by_region is None:
        lookup: dict[str, float] = {}
    else:
        lookup = dict(
            zip(
                result.by_region["region"],
                result.by_region["median_annual_growth"].astype(float),
                strict=True,
            )
        )
    _GROWTH_CACHE[country] = (time.monotonic(), lookup)
    return lookup


def clear_growth_cache() -> None:
    """Drop the cached index, so the next lookup recomputes it."""
    _GROWTH_CACHE.clear()


__all__ = [
    "GrowthResult",
    "clear_growth_cache",
    "growth_by_region_lookup",
    "growth_for_country",
]
