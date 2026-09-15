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
from app.infrastructure.ml.evaluation.harness import (
    ADMINISTRATIVE_USE_CLASSES,
    COUNTRY_REGION_SQL,
    COUNTRY_SOURCES,
    add_roll_category_features,
)
from app.infrastructure.ml.growth import Growth, GrowthSummaryMissingError, load_growth
from app.infrastructure.ml.recommender import (
    IMPLAUSIBLE_RATIO,
    PROXIMITY_FEATURES,
    Preferences,
    explain,
    flag_suspicious_value,
    recommend,
)
from app.infrastructure.ml.serving.fair_value import FairValueModel, load_fair_value_model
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
# — it is simply thirty years old. Recommending on it would be nonsense. The UK
# fair-value models are trained on this same window (scripts/train_fair_value_models.py).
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
            pv.id AS valuation_id, pv.property_id, pv.market_value, pv.category,
            pv.source, pv.valuation_date
        FROM property_valuations pv
        WHERE pv.source LIKE :source_pattern
          AND pv.market_value > 0
          {recency}
        ORDER BY pv.property_id, pv.valuation_date DESC
    ),
    sampled AS (
        SELECT
            p.id AS property_id,
            v.valuation_id,
            p.property_type,
            p.erf_size_sq_m,
            p.latitude,
            p.longitude,
            p.h3_8,
            p.country_code,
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
        -- Driven from the amenity table because a property without features cannot
        -- be scored on any stated preference; it would rank neutral beside properties
        -- that were genuinely measured, which is worse than being absent.
        FROM property_amenity_features af
        JOIN properties p ON p.id = af.property_id
        JOIN latest v ON v.property_id = p.id
        LEFT JOIN property_environment_features ef ON ef.property_id = p.id
        WHERE p.latitude IS NOT NULL
          -- The fair-value model's neighbourhood feature is keyed on it.
          AND p.h3_8 IS NOT NULL
          {filters}
        ORDER BY random()
        LIMIT :limit
    )
    -- The rest of what the fair-value model reads, joined to the sample rather than
    -- to every eligible sale, which in the UK is millions of rows.
    SELECT
        s.*,
        bf.building_count,
        bf.building_footprint_m2,
        bf.largest_building_m2,
        bf.footprint_ratio,
        pa.build_form,
        pa.tenure,
        pa.new_build
    FROM sampled s
    LEFT JOIN property_building_features bf ON bf.property_id = s.property_id
    LEFT JOIN price_paid_attributes pa ON pa.valuation_id = s.valuation_id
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


def _require_fair_value_model(country: str) -> FairValueModel:
    # No fallback to a cruder reference: a value score that silently changes what it
    # measures depending on which files are on disk is not a score anyone can read.
    model = load_fair_value_model(country)
    if model is None:
        raise HTTPException(
            503,
            f"The {country} fair-value model has not been trained, and every value score is "
            "measured against it. Train it with: PYTHONPATH=src/backend python "
            f"scripts/train_fair_value_models.py --country {country}",
        )
    return model


def _require_growth(db: Session, country: str) -> Growth:
    # Checked before the candidate query, which takes most of a minute nationally,
    # so a missing build step fails fast.
    try:
        return load_growth(db, country)
    except GrowthSummaryMissingError:
        raise HTTPException(
            503,
            "The repeat-sales growth summary has not been built, and growth is scored "
            "against it. Build it with: PYTHONPATH=src/backend python "
            "scripts/build_growth_summary.py",
        ) from None


def _value_basis(model: FairValueModel, country: str) -> str:
    error = model.held_out_metrics.get("median_abs_pct_error")
    measured = (
        f"; {error:.0%} median error on {'sales' if country == 'GB' else 'valuations'} "
        "it was not trained on"
        if error is not None
        else ""
    )
    return (
        f"valuation model's estimate, each property priced by one of {len(model.folds)} "
        f"models fitted without it{measured}"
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
    fair_value = _require_fair_value_model(country)
    growth = _require_growth(db, country)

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

    # The fair-value model is trained on market property only, so it has nothing to
    # say about municipal land, public infrastructure, unregistered or protected
    # parcels — whose roll values are not prices, and which nobody can buy. UK rows
    # are never administrative.
    administrative_excluded = 0
    if not df.empty:
        df = add_roll_category_features(df)
        administrative = df["use_class"].isin(ADMINISTRATIVE_USE_CLASSES)
        administrative_excluded = int(administrative.sum())
        df = df[~administrative].reset_index(drop=True)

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
    df["predicted_value"] = fair_value.predict(df)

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
        growth_by_region=growth.by_region,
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
            "administrative_excluded": administrative_excluded,
            "implausible_excluded": None if payload.include_implausible else excluded,
            "implausible_note": (
                None
                if payload.include_implausible
                else (
                    f"{excluded} of {len(df)} candidates were priced below "
                    f"1/{IMPLAUSIBLE_RATIO:.0f} of what the valuation model estimates for "
                    "them. That is not a discount anyone can act on — it is a short lease, "
                    "a family transfer, or a bad row — so they are left out. Set "
                    "include_implausible to see them."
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
            "value_basis": _value_basis(fair_value, country),
            "fair_value_model": {
                "trained_at": fair_value.trained_at,
                "training_rows": fair_value.n_training_rows,
                "trained_on_sales_since": fair_value.trained_on_sales_since,
                "held_out_metrics": fair_value.held_out_metrics,
            },
            "growth_available": bool(growth.by_region),
            "growth_note": (
                None
                if growth.by_region
                else (
                    f"Growth cannot be measured here: {growth.reason} The component is "
                    "dropped from the weighting rather than scored zero."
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
    growth = _require_growth(db, country)

    sales = pd.read_sql(
        text(APPRAISAL_SALES_QUERY),
        db.bind,
        params={"source_pattern": COUNTRY_SOURCES[country], "outward_prefix": f"{outward}%"},
    )

    # The district's own measured appreciation, not a national assumption — that
    # is the whole point of having built a repeat-sales index.
    district = sales["district"].mode()
    annual_growth = growth.by_region.get(district.iloc[0]) if not district.empty else None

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
