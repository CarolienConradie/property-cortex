"""
Preference-weighted property recommendations.

This is the endpoint the project exists for. Everything else answers "what is
this worth?"; this answers "which of these should *I* buy?" — and because the
answer differs per person, the weights arrive in the request rather than living
in the model.

The heavy lifting is in `ml/recommender.py`, which is pure pandas and knows
nothing about HTTP. This module's job is narrow: turn a preference payload into a
bounded candidate set, attach a fair-value reference, and hand both over.
"""

from __future__ import annotations

import logging
from datetime import date

import pandas as pd
from app.infrastructure.db.base import get_db
from app.infrastructure.ml.appraisal import find_comparables, split_postcode, verdict
from app.infrastructure.ml.evaluation.harness import COUNTRY_REGION_SQL, COUNTRY_SOURCES
from app.infrastructure.ml.growth import growth_by_region_lookup
from app.infrastructure.ml.recommender import (
    IMPLAUSIBLE_RATIO,
    PROXIMITY_FEATURES,
    Preferences,
    explain,
    flag_suspicious_value,
    recommend,
)
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

router = APIRouter()

# Scoring is relative to the candidate set, so the cap is not just a performance
# guard — it defines what "good" is compared against. Large enough that a
# shortlist is a real choice, small enough to score in one request.
MAX_CANDIDATES = 4000

# Property classes a person could actually buy. `other` is excluded by default
# because in the South African rolls it holds municipal land, public service
# infrastructure and unregistered parcels — carrying nominal values of R5,000 to
# R25,000 that are not prices at all. Left in, they win the value score outright:
# the fair-value reference reads them as a R250,000 property going for R10,000.
DEFAULT_PROPERTY_TYPES = ["house", "apartment", "farm", "commercial", "industrial", "vacant_land"]

# The same problem in the other direction. Below these figures a "market value"
# is a placeholder — a servitude, a sliver of municipal verge, a nominal entry —
# rather than what anyone would pay. Overridable via min_price.
MINIMUM_PLAUSIBLE_PRICE = {"ZA": 50_000.0, "GB": 20_000.0}

# How stale a price may be and still describe what a property is worth now.
# Price Paid runs from 1995, and a 1998 Brighton sale at £90,000 is not a bargain
# — it is simply thirty years old. Recommending on it would be nonsense, and
# leaving it in also poisons the fair-value benchmark for everything around it.
# South African rolls have one valuation per property, all current, so no cutoff
# applies there.
MAX_PRICE_AGE_YEARS = {"GB": 5}

# Recommendations are only as good as the features behind them, and a property
# with no amenity row would score neutral on every stated preference while
# appearing alongside properties that were genuinely measured. Those are excluded
# rather than quietly averaged in.
CANDIDATE_QUERY = """
    -- The recency cutoff lives inside this CTE, not in the outer WHERE, and that
    -- placement is the whole performance story. Price Paid holds 2.4m sales but
    -- only ~90k properties sold in the last five years; filtering by date first
    -- (via the valuation_date index) means the expensive "latest sale per
    -- property" pass runs over that small set instead of all 2.4m rows.
    WITH latest AS (
        SELECT DISTINCT ON (pv.property_id)
            pv.property_id, pv.market_value, pv.category, pv.source, pv.valuation_date
        FROM property_valuations pv
        WHERE pv.source LIKE :source_pattern
          AND pv.market_value > 0
          {recency}
        ORDER BY pv.property_id, pv.valuation_date DESC
    )
    SELECT
        p.id AS property_id,
        p.property_type,
        p.erf_size_sq_m,
        p.latitude,
        p.longitude,
        p.h3_9,
        v.market_value,
        v.category,
        v.valuation_date,
        {region_sql} AS municipality,
        af.dist_education_m,
        af.dist_health_m,
        af.dist_retail_m,
        af.dist_food_m,
        af.dist_recreation_m,
        af.dist_transport_m,
        af.dist_finance_m,
        af.dist_safety_m,
        af.dist_community_m,
        af.dist_rail_m,
        af.dist_beach_m,
        af.dist_viewpoint_m,
        af.dist_waterfront_m,
        af.dist_nature_m,
        af.nearest_amenity_m,
        af.amenity_count_1km,
        af.amenity_count_2km,
        ef.dist_coast_m,
        ef.elevation_m,
        ef.terrain_roughness_m
    -- Driven from the amenity table because a property without features cannot be
    -- scored on any stated preference; it would rank neutral beside properties
    -- that were genuinely measured, which is worse than being absent.
    FROM property_amenity_features af
    JOIN properties p ON p.id = af.property_id
    JOIN latest v ON v.property_id = p.id
    LEFT JOIN property_environment_features ef ON ef.property_id = p.id
    WHERE p.latitude IS NOT NULL
      {filters}
    ORDER BY random()
    LIMIT :limit
"""


class PreferencePayload(BaseModel):
    """One person's brief. Every field is optional; an empty body is valid."""

    country: str = "ZA"
    proximity: dict[str, float] = Field(default_factory=dict)
    min_size_sq_m: float | None = None
    min_price: float | None = None
    max_price: float | None = None
    property_types: list[str] | None = None
    regions: list[str] | None = None
    value_weight: float = 1.0
    fit_weight: float = 1.0
    growth_weight: float = 1.0
    limit: int = 25
    include_implausible: bool = False


# The benchmark has to be measured over every property, not over the sample. An
# H3-9 cell covers roughly a city block, so in a 4,000-row sample drawn from a
# whole country almost no cell holds five comparable properties and nearly
# everything falls back to a town-wide median — which then reads every ordinary
# house as far below "fair value". This fetches the medians for exactly the cells
# the sample touches, computed across the full table.
BENCHMARK_QUERY = """
    SELECT
        p.h3_9,
        p.property_type,
        count(*) AS n,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY v.market_value) AS median_value,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY p.erf_size_sq_m) AS median_size
    FROM properties p
    JOIN property_valuations v ON v.property_id = p.id
    WHERE v.source LIKE :source_pattern
      AND v.market_value > 0
      AND p.h3_9 = ANY(:cells)
      {recency}
    GROUP BY p.h3_9, p.property_type
"""

MIN_COMPARABLES = 5


# `property_amenity_features` is a view built by scripts/build_amenity_features.py
# from a computation that takes tens of minutes, so it is a build artifact rather
# than schema and deliberately has no migration. Absent, the candidate query
# fails with a bare UndefinedTable — which reads as a server fault rather than as
# "a build step has not been run". api/v1/ml.py answers the same question about
# an untrained model the same way.
def _require_amenity_features(db: Session) -> None:
    exists = db.execute(text("SELECT to_regclass('public.property_amenity_features')")).scalar()
    if exists is None:
        raise HTTPException(
            503,
            "Amenity features have not been built, and every recommendation is scored "
            "against them. Build them with: PYTHONPATH=src/backend python "
            "scripts/build_amenity_features.py",
        )


def _fair_value(df: pd.DataFrame, benchmarks: pd.DataFrame) -> tuple[pd.Series, str]:
    """
    A reference price to judge "cheap for what it is" against.

    The median of comparable properties nearby, adjusted for land extent. This is
    a baseline rather than the LightGBM model. When this was written the cell
    median *beat* the trained model under spatial cross-validation on UK data
    (R² 0.264 against 0.124). That no longer holds — the model now scores 0.679
    against the baseline's 0.223 in the UK and 0.497 against -0.155 in South
    Africa — so this is now the weaker reference, kept only until the recommender
    is switched over. It does still work identically in both countries.

    "Comparable" means same H3-9 cell *and same property type*. Cell alone is not
    enough: a vacant plot benchmarked against the houses around it reads as 90%
    under-priced when it is simply a different thing to buy.
    """
    keys = ["h3_9", "property_type"]
    columns = [*keys, "median_value", "median_size"]
    usable = (
        benchmarks[benchmarks["n"] >= MIN_COMPARABLES][columns]
        if not benchmarks.empty
        else pd.DataFrame(columns=columns)
    )
    # A left merge preserves df's row order, so the result lines up positionally.
    merged = df.merge(usable, on=keys, how="left")

    cell_median = pd.to_numeric(merged["median_value"], errors="coerce").set_axis(df.index)
    # Fall back through progressively coarser comparables rather than to nothing.
    region_type_median = df.groupby(["municipality", "property_type"])["market_value"].transform(
        "median"
    )
    region_median = df.groupby("municipality")["market_value"].transform("median")
    reference = cell_median.fillna(region_type_median).fillna(region_median)

    size = df["erf_size_sq_m"].astype(float)
    if size.notna().sum() > len(df) * 0.5:
        cell_size = (
            pd.to_numeric(merged["median_size"], errors="coerce")
            .set_axis(df.index)
            .fillna(df.groupby(keys)["erf_size_sq_m"].transform("median"))
        )
        # A property twice the size of its neighbours should cost more than they
        # do; the exponent keeps that sublinear, as land value per m² falls with
        # extent.
        ratio = (size / cell_size).clip(0.25, 4.0).fillna(1.0)
        reference = reference * (ratio**0.5)

    coverage = float(cell_median.notna().mean())
    return reference, (
        f"median of same-type properties in the same H3-9 cell across the whole dataset, "
        f"size-adjusted ({coverage:.0%} of results had {MIN_COMPARABLES}+ local comparables; "
        "the rest fall back to a region median)"
    )


@router.post("/recommendations")
def get_recommendations(payload: PreferencePayload, db: Session = Depends(get_db)):
    """
    Rank properties against stated preferences.

    The response carries a full breakdown per property — which component
    contributed what, and how far it actually is from each thing asked for —
    because a recommendation this expensive to act on should be interrogable.
    """
    country = payload.country.upper()
    if country not in COUNTRY_SOURCES:
        raise HTTPException(
            400, f"Unknown country '{country}'. Expected one of {list(COUNTRY_SOURCES)}."
        )
    _require_amenity_features(db)

    unknown = set(payload.proximity) - set(PROXIMITY_FEATURES)
    if unknown:
        raise HTTPException(
            400,
            f"Unknown preference(s) {sorted(unknown)}. Available: {sorted(PROXIMITY_FEATURES)}",
        )

    property_types = payload.property_types or DEFAULT_PROPERTY_TYPES
    min_price = payload.min_price
    if min_price is None:
        min_price = MINIMUM_PLAUSIBLE_PRICE.get(country)

    params: dict[str, object] = {
        "source_pattern": COUNTRY_SOURCES[country],
        "limit": MAX_CANDIDATES,
    }
    # Price and type filters are pushed into SQL so the candidate sample is drawn
    # from properties that already qualify. Sampling first and filtering after
    # would return a near-empty shortlist for any narrow budget.
    filters = ""
    if payload.max_price is not None:
        filters += " AND v.market_value <= :max_price"
        params["max_price"] = payload.max_price
    if min_price is not None:
        filters += " AND v.market_value >= :min_price"
        params["min_price"] = min_price
    if payload.min_size_sq_m is not None:
        filters += " AND p.erf_size_sq_m >= :min_size"
        params["min_size"] = payload.min_size_sq_m
    max_age = MAX_PRICE_AGE_YEARS.get(country)
    filters += " AND p.property_type = ANY(:types)"
    params["types"] = property_types
    if payload.regions:
        filters += f" AND lower({COUNTRY_REGION_SQL[country]}) = ANY(:regions)"
        params["regions"] = [r.lower() for r in payload.regions]

    recency_sql = (
        " AND pv.valuation_date >= (CURRENT_DATE - make_interval(years => :max_age))"
        if max_age is not None
        else ""
    )
    if max_age is not None:
        params["max_age"] = max_age

    query = CANDIDATE_QUERY.format(
        region_sql=COUNTRY_REGION_SQL[country],
        filters=filters,
        recency=recency_sql,
    )
    df = pd.read_sql(text(query), db.bind, params=params)

    if df.empty:
        return {
            "country": country,
            "candidates_considered": 0,
            "results": [],
            "note": (
                "No property matched those hard filters. Price, size and type are "
                "applied before scoring, so they are never traded away — widen one."
            ),
        }

    # score_fit skips a preference whose column is missing, and logs at debug —
    # which means a request asking for "beach" could come back ranked purely on
    # schools with nothing to say so. Checked here instead, where it can be told.
    missing = [
        name
        for name, weight in payload.proximity.items()
        if weight > 0 and PROXIMITY_FEATURES[name] not in df.columns
    ]
    if missing:
        raise HTTPException(
            503,
            f"Preference(s) {sorted(missing)} cannot be scored: the feature has not been "
            f"built for {country} yet. Re-run scripts/build_amenity_features.py.",
        )

    df["market_value"] = df["market_value"].astype(float)
    benchmark_recency = (
        " AND v.valuation_date >= (CURRENT_DATE - make_interval(years => :max_age))"
        if max_age is not None
        else ""
    )
    benchmark_params: dict[str, object] = {
        "source_pattern": COUNTRY_SOURCES[country],
        "cells": df["h3_9"].dropna().unique().tolist(),
    }
    if max_age is not None:
        benchmark_params["max_age"] = max_age
    benchmarks = pd.read_sql(
        text(BENCHMARK_QUERY.format(recency=benchmark_recency)), db.bind, params=benchmark_params
    )

    df["predicted_value"], value_basis = _fair_value(df, benchmarks)

    growth = growth_by_region_lookup(db, country=country)

    prefs = Preferences(
        proximity=payload.proximity,
        min_size_sq_m=payload.min_size_sq_m,
        max_price=payload.max_price,
        min_price=min_price,
        property_types=property_types,
        regions=payload.regions,
        value_weight=payload.value_weight,
        fit_weight=payload.fit_weight,
        growth_weight=payload.growth_weight,
    )

    ranked = recommend(
        df,
        prefs,
        growth_by_region=growth,
        limit=min(payload.limit, 100),
        include_implausible=payload.include_implausible,
    )
    excluded = int(flag_suspicious_value(df).sum())

    results = []
    for _, row in ranked.iterrows():
        results.append(
            {
                "property_id": str(row["property_id"]),
                "municipality": row["municipality"],
                "property_type": row["property_type"],
                "category": row["category"],
                "market_value": float(row["market_value"]),
                "fair_value_estimate": round(float(row["predicted_value"]), 2),
                "erf_size_sq_m": (
                    float(row["erf_size_sq_m"]) if pd.notna(row["erf_size_sq_m"]) else None
                ),
                "latitude": float(row["latitude"]),
                "longitude": float(row["longitude"]),
                **explain(row, prefs),
            }
        )

    return {
        "country": country,
        "candidates_considered": len(df),
        "returned": len(ranked),
        "filters_applied": {
            "property_types": property_types,
            "min_price": min_price,
            "max_price": payload.max_price,
            "min_size_sq_m": payload.min_size_sq_m,
            "max_price_age_years": max_age,
            "implausible_excluded": None if payload.include_implausible else excluded,
            "implausible_note": (
                None
                if payload.include_implausible
                else (
                    f"{excluded} of {len(df)} candidates were priced below "
                    f"1/{IMPLAUSIBLE_RATIO:.0f} of what comparable properties on the same "
                    "block fetch. That is not a discount anyone can act on — it is a "
                    "short lease, a family transfer, or a bad row — so they are left out. "
                    "Set include_implausible to see them."
                )
            ),
            # Both defaults are opinions, so they are stated rather than assumed.
            "defaults_note": (
                "Municipal and public-infrastructure parcels (property_type 'other') and "
                f"values under {min_price:,.0f} are excluded by default — they carry nominal "
                "figures rather than prices, and would otherwise top the value ranking."
                if not payload.property_types and payload.min_price is None
                else None
            ),
        },
        # Scores are relative to the candidate set, so this is not a footnote —
        # it is what the numbers mean.
        # Stated in the payload, not just the UI, because an API consumer can
        # otherwise reasonably assume a recommender returns things you can buy.
        "on_market": False,
        "on_market_note": (
            "These are not listings. South African rolls carry every property in the "
            "municipality whether or not it is for sale, and Price Paid records sales "
            "that have already completed. Neither source is a for-sale feed, and no "
            "listings pipeline is currently populated. Read a result as 'this kind of "
            "property, in this spot, at this sort of price is good value for what you "
            "asked for' — not as something you can go and offer on today."
        ),
        "scoring": {
            "relative_to": "the sampled candidate set, not the whole market",
            "value_basis": value_basis,
            "growth_available": bool(growth),
            "growth_note": (
                None
                if growth
                else (
                    "Growth cannot be measured here: South African rolls carry one "
                    "valuation per property, so there are no repeat sales. The "
                    "component is dropped from the weighting rather than scored zero."
                )
            ),
        },
        "results": results,
    }


@router.get("/preferences")
def list_preferences():
    """What can be asked for, so the UI need not hardcode a list that drifts."""
    return {
        "proximity": sorted(PROXIMITY_FEATURES),
        "components": ["value", "fit", "growth"],
    }


# ---------------------------------------------------------------- appraisal

# Comparable sales for one postcode district. Kept narrow deliberately: the
# appraisal engine wants real transactions near the address, not a national
# sample, and an outward-code prefix is both the natural unit and indexable.
APPRAISAL_SALES_QUERY = """
    SELECT
        p.postcode,
        p.property_type,
        v.market_value,
        v.valuation_date,
        lower(v.category) AS district
    FROM properties p
    JOIN property_valuations v ON v.property_id = p.id
    WHERE v.source LIKE :source_pattern
      AND v.market_value > 0
      AND p.postcode IS NOT NULL
      AND upper(replace(p.postcode, ' ', '')) LIKE :outward_prefix
"""


class AppraisalPayload(BaseModel):
    """An asking price the buyer found somewhere, and where it is."""

    postcode: str
    property_type: str = "house"
    asking_price: float
    country: str = "GB"


@router.post("/appraise")
def appraise(payload: AppraisalPayload, db: Session = Depends(get_db)):
    """
    Judge an asking price against what comparable properties actually sold for.

    No open UK feed of on-sale properties exists, so this deliberately takes the
    price from wherever the buyer found it rather than pretending to have a
    listings database. The engine behind it is the same recorded-sales data
    everything else here is built on.
    """
    country = payload.country.upper()
    if country != "GB":
        raise HTTPException(
            400,
            "Appraisal is UK-only. South African rolls carry one municipal valuation per "
            "property rather than transactions, so there are no comparable sales to "
            "judge an asking price against.",
        )
    if payload.asking_price <= 0:
        raise HTTPException(400, "asking_price must be greater than zero.")

    parts = split_postcode(payload.postcode)
    if parts is None:
        raise HTTPException(400, f"'{payload.postcode}' is not a valid UK postcode.")
    outward = parts[0]

    sales = pd.read_sql(
        text(APPRAISAL_SALES_QUERY),
        db.bind,
        params={"source_pattern": COUNTRY_SOURCES[country], "outward_prefix": f"{outward}%"},
    )

    # The district's own measured appreciation, not a national assumption — that
    # is the whole point of having built a repeat-sales index.
    growth = growth_by_region_lookup(db, country=country)
    district = sales["district"].mode()
    annual_growth = growth.get(district.iloc[0]) if not district.empty else None

    comparables = find_comparables(
        sales,
        payload.postcode,
        payload.property_type,
        annual_growth=annual_growth,
    )

    # Price Paid is published with a lag, so the ageing adjustment runs past the
    # last observed sale. That tail is extrapolation, not measurement, and how
    # much of it there is decides whether the benchmark is worth trusting.
    latest_observed = pd.to_datetime(sales["valuation_date"]).max()
    extrapolated_years = (
        round((pd.Timestamp(date.today()) - latest_observed).days / 365.25, 1)
        if pd.notna(latest_observed)
        else None
    )
    # Prefer the age-adjusted median; fall back to the raw one, saying which.
    benchmark = comparables.aged_from_median or comparables.median

    return {
        "postcode": parts[2],
        "property_type": payload.property_type,
        "asking_price": payload.asking_price,
        "benchmark": round(benchmark, 2) if benchmark else None,
        "benchmark_basis": (
            "age-adjusted median of comparable sales"
            if comparables.aged_from_median
            else "median of comparable sales, not age-adjusted"
        ),
        "verdict": verdict(payload.asking_price, benchmark),
        "comparables": {
            "level": comparables.level,
            "n": comparables.n,
            "median": comparables.median,
            "lower_quartile": comparables.lower_quartile,
            "upper_quartile": comparables.upper_quartile,
            "oldest": comparables.oldest.isoformat() if comparables.oldest else None,
            "newest": comparables.newest.isoformat() if comparables.newest else None,
            "notes": comparables.notes,
        },
        "annual_growth": annual_growth,
        "extrapolation": {
            "last_observed_sale": (
                latest_observed.date().isoformat() if pd.notna(latest_observed) else None
            ),
            "years_beyond_data": extrapolated_years,
            "note": (
                (
                    f"The most recent sale on record here is {latest_observed.date().isoformat()}. "
                    f"Roughly {extrapolated_years} years of the age adjustment therefore rest on "
                    "the historic growth rate continuing, which is an assumption rather than a "
                    "measurement — UK prices flattened after 2022. Treat the benchmark as a "
                    "floor-level estimate, not a forecast."
                )
                if extrapolated_years and extrapolated_years > 0.5
                else None
            ),
        },
        "disclaimer": (
            "Comparable sold prices are evidence, not a valuation. The UK valuation "
            "model's honest median error is 26%, and no adjustment is made for condition, "
            "extensions, lease length or floor area — none of which Price Paid records."
        ),
    }
