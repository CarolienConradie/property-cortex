"""
Evaluation harness: the same model scored under progressively honest splits.

Running this produces the table at the centre of the project's argument — one
model, one feature set, four numbers that differ only in how the data was
divided and how the neighbourhood feature was built.
"""

import logging
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, r2_score
from sqlalchemy import text
from sqlalchemy.orm import Session

from .conformal import DEFAULT_ALPHA, calibrate, coverage_report
from .features import NeighbourhoodPriceEncoder, leaky_neighbourhood_feature
from .roll_categories import classify_roll_category
from .splits import (
    NotEnoughPeriodsError,
    cross_town_splits,
    last_complete_year,
    random_kfold,
    spatial_block_kfold,
    spatial_holdout,
    temporal_splits,
)

logger = logging.getLogger(__name__)

# Eligible target sources, per country. Anything not listed here — notably the
# synthetic rows written by scripts/seed.py — can never reach the model.
#
# The two countries' targets are DIFFERENT QUANTITIES: South Africa's is a
# municipal valuation (a mass-appraisal estimate for rating), the UK's is an
# actual sale price. Their accuracy numbers are not comparable like for like,
# which is why evaluation is always scoped to one country at a time.
COUNTRY_SOURCES = {
    "GB": "land_registry_%",
}

# Which column identifies the region that cross-region CV holds out. UK rows all
# share one source (a Price Paid vintage) and carry the district in `category`
# instead, so the region cannot be read off the source here. Getting this wrong
# collapses every UK row into a single region and silently makes cross-region CV
# impossible.
#
# Kept as a per-country map although only one country is left. The mapping is
# the thing that varies between countries, and a second country's provenance
# will not look like Price Paid's either.
COUNTRY_REGION_SQL = {
    "GB": "lower(v.category)",
}
DEFAULT_COUNTRY = "GB"

# The districts the published UK evaluation is scored on, fixed so figures stay
# comparable between regenerations. Not a national evaluation, for two reasons
# that are both feasibility: cross-district validation holds out one district per
# fold and England and Wales have 467, and the harness reads the frame into
# memory before sampling, which at 29.6m sales does not fit. Urban and rural,
# north and south.
#
# Lives here rather than in the script that writes the report, because more than
# one measurement is scored on them now and a second copy of the list would be a
# second answer to "which districts are these numbers about".
EVALUATION_REGIONS: dict[str, list[str] | None] = {
    "GB": [
        "birmingham",
        "blackpool",
        "bournemouth, christchurch and poole",
        "bradford",
        "brighton and hove",
        "buckinghamshire",
        "city of kingston upon hull",
        "cornwall",
        "county durham",
        "leeds",
        "liverpool",
        "north yorkshire",
        "sheffield",
        "somerset",
        "wiltshire",
        "york",
    ],
}

# What a group-conditional (Mondrian) correction is grouped by, per country. The
# group has to be readable from the features and never from the price, so build
# form qualifies and the sale price does not. Build form is also the field the
# loader used to discard, which makes it the most interesting cut available.
CONFORMAL_GROUP_COLUMN = {"GB": "build_form"}

TRAINING_QUERY_TEMPLATE = """
    SELECT
        p.id AS property_id,
        p.property_type,
        p.erf_size_sq_m,
        p.latitude,
        p.longitude,
        p.h3_8,
        p.h3_9,
        p.location_accuracy,
        p.country_code,
        v.category,
        v.market_value,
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
        af.nearest_amenity_m,
        af.amenity_count_1km,
        af.amenity_count_2km,
        ef.dist_coast_m,
        ef.elevation_m,
        ef.terrain_roughness_m,
        bf.building_count,
        bf.building_footprint_m2,
        bf.largest_building_m2,
        bf.footprint_ratio,
        pa.build_form,
        pa.tenure,
        pa.new_build
    FROM properties p
    INNER JOIN property_valuations v ON v.property_id = p.id
    {sample_join}
    -- LEFT so the model still trains if amenity features have not been built.
    LEFT JOIN property_amenity_features af ON af.property_id = p.id
    LEFT JOIN property_environment_features ef ON ef.property_id = p.id
    LEFT JOIN property_building_features bf ON bf.property_id = p.id
    LEFT JOIN price_paid_attributes pa ON pa.valuation_id = v.id
    WHERE p.country_code = :country
      AND v.source LIKE :source_pattern
      AND v.market_value > 0
      AND p.h3_8 IS NOT NULL
      {region_filter}
      {since_filter}
    ORDER BY p.id
"""

# Draw the sample in the database, on the narrowest possible rows.
#
# The sample used to be taken in pandas, which meant `read_sql` first fetched
# every eligible row. For the UK that is 29.6m sales across ~35 columns, sorted
# by property id server-side, to keep 2m of them — and on a developer machine it
# does not complete:
#
#     psycopg.errors.DiskFull: could not write to file
#     "base/pgsql_tmp/pgsql_tmp4341.2": No space left on device
#
# This CTE ranks the same strata over three narrow columns instead of the full
# row, so the sort Postgres has to spill is a uuid and two keys rather than every
# feature. The wide query then joins to the 2m surviving ids.
#
# The arithmetic matches what the pandas sampler did: proportional within each
# region and year, and never fewer than one row per stratum, so a thin district
# cannot vanish and leave cross-region CV with nothing to hold out. Ordering by
# md5(id || seed) makes the draw deterministic in the seed without a sort key
# that depends on the order rows happen to arrive in.
SAMPLE_CTE_TEMPLATE = """
    WITH eligible AS (
        SELECT v.id AS valuation_id,
               {region_sql} AS region,
               EXTRACT(YEAR FROM v.valuation_date) AS yr
        FROM properties p
        INNER JOIN property_valuations v ON v.property_id = p.id
        WHERE p.country_code = :country
          AND v.source LIKE :source_pattern
          AND v.market_value > 0
          AND p.h3_8 IS NOT NULL
          {region_filter}
          {since_filter}
    ),
    ranked AS (
        SELECT valuation_id,
               row_number() OVER (
                   PARTITION BY region, yr
                   ORDER BY md5(CAST(valuation_id AS text) || CAST(:sample_seed AS text))
               ) AS rn,
               count(*) OVER (PARTITION BY region, yr) AS stratum_n,
               count(*) OVER () AS total_n
        FROM eligible
    )
    SELECT valuation_id
    FROM ranked
    WHERE rn <= GREATEST(
        1,
        ROUND(
            CAST(stratum_n AS numeric)
            * LEAST(1, CAST(:max_rows AS numeric) / CAST(total_n AS numeric))
        )
    )
"""

# Price Paid's own description of each sale: detached, semi-detached, terraced or
# flat; freehold or leasehold; new build or not. UK only — a South African roll row
# has none of these, and adding constant columns to its model would still perturb it,
# because LightGBM samples columns per tree. See migration 022 and
# scripts/backfill_price_paid_attributes.py.
PRICE_PAID_CATEGORICAL = ["build_form", "tenure"]
PRICE_PAID_NUMERIC = ["new_build"]
PRICE_PAID_COUNTRIES = frozenset({"GB"})
# Toggle for measurement; see the model card.
PRICE_PAID_FEATURES_ENABLED = True

# Distances to OpenStreetMap amenities. These carry no leakage risk: they are
# derived from geography rather than from the target, so a property's values are
# identical whether it lands in the training or the test fold.
AMENITY_FEATURES = [
    "log_dist_education_m",
    "log_dist_health_m",
    "log_dist_retail_m",
    "log_dist_food_m",
    "log_dist_recreation_m",
    "log_dist_transport_m",
    "log_dist_finance_m",
    "log_dist_safety_m",
    "log_dist_community_m",
    "log_dist_rail_m",
    "log_nearest_amenity_m",
    "amenity_count_1km",
    "amenity_count_2km",
]

# Raw latitude and longitude are deliberately excluded. A tree that splits on
# latitude has learned nothing transferable when the test town sits at different
# coordinates, and measurement bears this out: dropping them alongside the
# amenity features moves cross-town R² from -2.19 to -0.48 while leaving the
# in-town score unchanged within fold noise. Amenity distances carry the same
# "where is this" information in a form that transfers — 500m from a school
# means the same thing in Oudtshoorn and in Caledon.
# Physical geography. Distance to coast is the one the coverage map argued for:
# average distance to the sea ranks the four municipalities in exactly reverse
# order of their median value, from 2.5 km (Mossel Bay, R885k) to 65 km
# (Theewaterskloof, R125k). Unlike the `municipality` categorical, a distance can
# transfer to a fifth town.
ENVIRONMENT_FEATURES = [
    "log_dist_coast_m",
    "elevation_m",
    "terrain_roughness_m",
]

# What stands on the plot, from Google Open Buildings footprints inside the parcel
# outline (see scripts/build_building_features.py). The rolls give extent and
# location only, so a cottage and a mansion on the same size of erf looked
# identical — the reason the model compressed its predictions toward the middle.
# Footprint area tracks roll value with a Spearman correlation of 0.76 on built
# residential plots, and agrees with the roll's own built/vacant flag (85% of
# improved plots show a building, 15% of vacant ones).
#
# Deliberately NOT imputed. A property without a parcel outline — all of
# Oudtshoorn, whose service was emptied in August 2026 — is unknown, which is not
# the same as having no buildings; LightGBM handles the missing value natively,
# and filling it with a median would tell the model something false.
BUILDING_FEATURES = [
    "log_building_footprint_m2",
    "log_largest_building_m2",
    "building_count",
    "footprint_ratio",
]

# When the price was recorded. The UK data spans 1995-2024 of NOMINAL prices, so
# two identical houses differ by roughly 5-7% per year of compounding purely from
# when they sold. Without this the model is asked to fit differences that are
# mostly just the date, and it showed: the first UK evaluation scored 0.124 under
# spatial blocking against 0.264 for a trivial cell-median baseline — the model
# lost to the baseline. South Africa never exposed the gap, because each
# municipality has a single roll year and there was no time dimension to miss.
TIME_FEATURES = ["sale_year"]

# England and Wales hold ~28m eligible sales. At 0.50 KB a row that is a 13.7 GB
# DataFrame before the design matrix copies it, before LightGBM builds its own
# dataset, and before five cross-validation folds — which does not fit in memory
# and would fail hours into a run.
#
# A model does not need 28m rows. The marginal sale stops informing it long
# before that, and the honest scores are set by how the data is SPLIT rather
# than by how much of it there is. What matters is that the cap samples rather
# than truncates: taking the first N rows of an unordered query is exactly the
# bug that made the original .iloc split meaningless.
MAX_TRAINING_ROWS = 2_000_000

NUMERIC_FEATURES = [
    "log_erf_size",
    *AMENITY_FEATURES,
    *ENVIRONMENT_FEATURES,
    *BUILDING_FEATURES,
    *TIME_FEATURES,
]
# Whether a plot is built on, and what it is used for, read from the roll's
# category in one vocabulary across all four municipalities. The raw `category`
# stays alongside: within a town its finer labels still carry information, while
# these two are what transfers between towns. See roll_categories.py.
ROLL_CATEGORY_FEATURES = ["use_class", "development"]

# Use classes whose roll "value" is not a price, so they are not a valuation
# target. Municipal land, public-service infrastructure, unregistered parcels and
# protected sites are rated administratively and never traded: their values sit at
# a median of R1,000-R25,000, with up to 53% under R5,000, beside a residential
# median of R350,000. Left in, the model scored 88-90% error on them and — worse —
# learned from them: training without them improved error on market property by
# 1.4-1.9 points on identical rows, at each of three seeds.
#
# Excluded by what the property IS, never by how cheap it is. A price floor would
# also cut the ~6,000 genuinely low-value residential stands (median R35,000) that
# are exactly the properties the model is worst at and most needs to see.
#
# Everything published reports the all-parcels figure beside the scoped one; see
# scripts/generate_evaluation_report.py. Scoping a target without saying so is how
# an evaluation starts to flatter itself.
ADMINISTRATIVE_USE_CLASSES = frozenset({"municipal", "public_service", "unregistered", "protected"})
SCOPES = ("market", "all")
CATEGORICAL_FEATURES = ["property_type", "category", "municipality", *ROLL_CATEGORY_FEATURES]


def add_roll_category_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Derive `use_class` and `development` from the valuation-roll category.

    Shared by training and serving, like add_derived_features, so a served row
    and a trained row cannot disagree about what a category means. Only South
    African rows carry a roll category; a UK row's `category` is its district,
    so UK rows get the neutral values rather than a misreading of a place name.
    """
    raw = df["category"].astype("object")
    is_roll = (
        df["country_code"].astype("object").eq("ZA")
        if "country_code" in df
        else pd.Series(True, index=df.index)
    )
    pairs = [
        classify_roll_category(cat) if roll else ("unspecified", "unknown")
        for cat, roll in zip(raw.where(raw.notna(), None), is_roll, strict=True)
    ]
    df["use_class"] = [use for use, _ in pairs]
    df["development"] = [dev for _, dev in pairs]
    return df


# Value drivers differ sharply by class. A farm's worth turns on water rights and
# arable land, a flat's on floor area and location; the residual analysis measured
# ~90% median error on farms against ~53% on commercial. One model spanning all of
# them is fitting an average of unrelated relationships, so each class is scored
# on its own.
PROPERTY_CLASSES = {
    "residential": ("house", "apartment"),
    "farm": ("farm",),
    "commercial": ("commercial",),
    "industrial": ("industrial",),
    "vacant_land": ("vacant_land",),
}

# Below this a spatial-block fold cannot be formed reliably, so the class is
# reported as unmodellable rather than given a meaningless score.
MIN_ROWS_PER_CLASS = 1500


def split_by_property_class(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Partition an evaluation frame into modellable property classes."""
    out: dict[str, pd.DataFrame] = {}
    for name, types in PROPERTY_CLASSES.items():
        subset = df[df["property_type"].astype(str).isin(types)]
        if len(subset) >= MIN_ROWS_PER_CLASS:
            out[name] = subset.reset_index(drop=True)
    return out


@dataclass
class FoldResult:
    strategy: str
    model: str
    r2: float
    mae_log: float
    median_ape: float
    n_test: int


@dataclass
class EvaluationReport:
    folds: list[FoldResult] = field(default_factory=list)

    def add(self, **kwargs: Any) -> None:
        self.folds.append(FoldResult(**kwargs))

    def to_frame(self) -> pd.DataFrame:
        raw = pd.DataFrame([f.__dict__ for f in self.folds])
        return (
            raw.groupby(["model", "strategy"])
            .agg(
                r2=("r2", "mean"),
                r2_sd=("r2", "std"),
                mae_log=("mae_log", "mean"),
                median_ape=("median_ape", "mean"),
                n_test=("n_test", "sum"),
                folds=("r2", "size"),
            )
            .reset_index()
            .sort_values(["model", "strategy"])
        )


def add_derived_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Derive the amenity columns the model consumes.

    Shared by training and serving so a served row and a trained row cannot
    disagree about what a feature means. Distances are heavily right-skewed and
    their effect is multiplicative — 100m vs 200m from a school matters far more
    than 8km vs 8.1km — so they are log-scaled.
    """
    for column in AMENITY_FEATURES + ENVIRONMENT_FEATURES + BUILDING_FEATURES:
        if column.startswith("log_"):
            raw = column[4:]
            df[column] = np.log1p(df[raw].astype(float)) if raw in df else np.nan
        elif column in df:
            df[column] = df[column].astype(float)
        else:
            df[column] = np.nan
    return df


def load_evaluation_frame(
    db: Session,
    country: str = DEFAULT_COUNTRY,
    max_rows: int | None = MAX_TRAINING_ROWS,
    seed: int = 42,
    scope: str = "market",
    regions: list[str] | None = None,
    since: date | None = None,
) -> pd.DataFrame:
    """
    Load one country's evaluation frame.

    `scope="market"` (the default) leaves out administrative parcels, whose roll
    values are not prices — see ADMINISTRATIVE_USE_CLASSES. `scope="all"` keeps
    every row, and exists so the all-parcels figure can always be reported beside
    the scoped one. UK rows are never administrative, so scope does not change them.
    """
    if country not in COUNTRY_SOURCES:
        raise ValueError(f"Unknown country '{country}'. Known: {sorted(COUNTRY_SOURCES)}")
    if scope not in SCOPES:
        raise ValueError(f"Unknown scope '{scope}'. Known: {list(SCOPES)}")
    region_sql = COUNTRY_REGION_SQL[country]
    params: dict[str, Any] = {"country": country, "source_pattern": COUNTRY_SOURCES[country]}
    region_filter = ""
    if regions:
        region_filter = f"AND {region_sql} = ANY(:regions)"
        params["regions"] = [r.lower() for r in regions]
    since_filter = ""
    if since is not None:
        # Sales on or after `since` only: the recommender prices recent sales, and a
        # model for that job is trained on the same window.
        since_filter = "AND v.valuation_date >= :since"
        params["since"] = since
    sample_join = ""
    if max_rows is not None:
        sample_cte = SAMPLE_CTE_TEMPLATE.format(
            region_sql=region_sql, region_filter=region_filter, since_filter=since_filter
        )
        sample_join = f"INNER JOIN ({sample_cte}) sampled ON sampled.valuation_id = v.id"
        params["max_rows"] = max_rows
        params["sample_seed"] = str(seed)

    query = text(
        TRAINING_QUERY_TEMPLATE.format(
            region_sql=region_sql,
            region_filter=region_filter,
            since_filter=since_filter,
            sample_join=sample_join,
        )
    )
    df = pd.read_sql(query, db.bind, params=params)
    if df.empty:
        raise ValueError(
            f"No eligible rows for country '{country}'. Run that country's ingest first."
        )
    df = prepare_target_and_categories(df)
    # Before the categorical casts and the imputation medians below, so neither
    # is computed over rows that are about to be dropped.
    if scope == "market":
        administrative = df["use_class"].isin(ADMINISTRATIVE_USE_CLASSES)
        if administrative.any():
            logger.info(
                "scope=market: excluding %d administrative parcels of %d rows",
                int(administrative.sum()),
                len(df),
            )
            df = df[~administrative].reset_index(drop=True)
    df = prepare_model_columns(df)
    df[IMPUTED_FEATURES] = df[IMPUTED_FEATURES].fillna(df[IMPUTED_FEATURES].median())

    logger.info(
        "Loaded %d %s rows across %d regions", len(df), country, df["municipality"].nunique()
    )
    return df.reset_index(drop=True)


# Filled with the training median when missing. Building features are deliberately
# not in this list; see BUILDING_FEATURES.
IMPUTED_FEATURES = AMENITY_FEATURES + ENVIRONMENT_FEATURES


def prepare_target_and_categories(df: pd.DataFrame) -> pd.DataFrame:
    """
    First half of turning query rows into model rows: target, size, roll category.

    Split from prepare_model_columns so the market-scope filter can sit between
    them, and shared with the recommender so the rows it prices are derived exactly
    as the rows the model was trained on.
    """
    df["market_value"] = df["market_value"].astype(float)
    df["erf_size_sq_m"] = df["erf_size_sq_m"].astype(float)
    # Values span R500 to R209m, so the model is fitted in log space; a 10%
    # error on a shack and on a wine farm then cost the same.
    df["log_value"] = np.log(df["market_value"])
    df["log_erf_size"] = np.log(df["erf_size_sq_m"].clip(lower=1)).fillna(0)
    # Before `category` is filled and cast: the classifier reads the raw label.
    return add_roll_category_features(df)


def prepare_model_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Second half: categorical casts, Price Paid attributes, sale year, derived features."""
    df["property_type"] = df["property_type"].fillna("unknown").astype("category")
    df["category"] = df["category"].fillna("unknown").astype("category")
    df["municipality"] = df["municipality"].astype("category")
    df = prepare_price_paid_columns(df)

    df["sale_year"] = pd.to_datetime(df["valuation_date"]).dt.year.astype(float)

    return add_derived_features(df)


def prepare_price_paid_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Build form, tenure and new-build status, in the form the model consumes.

    Shared by training and serving. It used to live only in prepare_model_columns,
    and the serving path derived its row separately and skipped it. A UK sale the
    attributes backfill could not match then reached the model with new_build =
    None, which a one-row frame types `object`, and LightGBM refused it — a 500
    for each of the 2,847 such sales. Its build form also arrived as *missing*
    rather than as the "unknown" category training had learned for those rows.

    Unmatched sales are "unknown", not a guessed category, and new_build is a
    float so a missing value is NaN, which LightGBM reads as missing. A frame
    without these columns — a South African roll row — passes through unchanged.
    """
    for column in PRICE_PAID_CATEGORICAL:
        if column in df:
            df[column] = df[column].fillna("unknown").astype("category")
    for column in PRICE_PAID_NUMERIC:
        if column in df:
            df[column] = df[column].astype(float)
    return df


def _uses_price_paid(df: pd.DataFrame) -> bool:
    return (
        PRICE_PAID_FEATURES_ENABLED
        and "country_code" in df
        and set(df["country_code"].astype(str).unique()) <= PRICE_PAID_COUNTRIES
        and all(column in df for column in PRICE_PAID_CATEGORICAL + PRICE_PAID_NUMERIC)
    )


def _design_matrix(df: pd.DataFrame, neighbourhood: pd.DataFrame | None) -> pd.DataFrame:
    price_paid = _uses_price_paid(df)
    numeric = NUMERIC_FEATURES + (PRICE_PAID_NUMERIC if price_paid else [])
    categorical = CATEGORICAL_FEATURES + (PRICE_PAID_CATEGORICAL if price_paid else [])
    parts = [df[numeric].reset_index(drop=True)]
    if neighbourhood is not None:
        parts.append(neighbourhood.reset_index(drop=True))
    cats = df[categorical].reset_index(drop=True)
    for col in categorical:
        cats[col] = cats[col].astype("category")
    parts.append(cats)
    return pd.concat(parts, axis=1)


def _score(y_true: np.ndarray, y_pred: np.ndarray, **meta: Any) -> dict:
    # Errors are reported in log space and as a percentage in rand, because an
    # R² on log values is easy to over-read.
    ape = np.abs(np.expm1(y_pred - y_true))
    return {
        "r2": float(r2_score(y_true, y_pred)),
        "mae_log": float(mean_absolute_error(y_true, y_pred)),
        "median_ape": float(np.median(ape)),
        "n_test": int(len(y_true)),
        **meta,
    }


def _regressor(seed: int):
    import lightgbm as lgb

    return lgb.LGBMRegressor(
        n_estimators=400,
        learning_rate=0.05,
        num_leaves=31,
        min_child_samples=20,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=seed,
        verbosity=-1,
    )


def fit_honest_model(train: pd.DataFrame, seed: int = 42):
    """
    Fit the evaluated model on one training set: the encoder, then LightGBM on top.

    Returns (encoder, model, feature_columns). To predict other rows, encode them
    WITHOUT a target, build the design matrix and select `feature_columns`.
    """
    y_train = train["log_value"].to_numpy()
    encoder = NeighbourhoodPriceEncoder().fit(train, y_train)
    X_train = _design_matrix(train, encoder.transform(train, y_train))  # leave-one-out
    model = _regressor(seed)
    model.fit(X_train, y_train)
    return encoder, model, list(X_train.columns)


def _fit_predict(train: pd.DataFrame, test: pd.DataFrame, leaky: bool, seed: int):
    y_train = train["log_value"].to_numpy()
    y_test = test["log_value"].to_numpy()

    if not leaky:
        encoder, model, columns = fit_honest_model(train, seed)
        X_test = _design_matrix(test, encoder.transform(test))[columns]  # no target passed
        return y_test, model.predict(X_test)

    # The wrong way: neighbourhood means computed across train and test together,
    # each property included in its own average.
    combined = pd.concat([train, test], ignore_index=True)
    all_y = np.concatenate([y_train, y_test])
    feature = leaky_neighbourhood_feature(combined, all_y)
    n_train = len(train)
    train_nb = pd.DataFrame({"neighbourhood_log_value": feature.iloc[:n_train].to_numpy()})
    test_nb = pd.DataFrame({"neighbourhood_log_value": feature.iloc[n_train:].to_numpy()})
    train_nb["neighbourhood_level"] = 8
    test_nb["neighbourhood_level"] = 8

    X_train = _design_matrix(train, train_nb)
    X_test = _design_matrix(test, test_nb)[X_train.columns]
    model = _regressor(seed)
    model.fit(X_train, y_train)
    return y_test, model.predict(X_test)


def _baseline_predict(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    """Cell median log value, falling back to the town then the global median."""
    cell = train.groupby("h3_8", observed=True)["log_value"].median()
    town = train.groupby(train["municipality"].astype(str), observed=True)["log_value"].median()
    overall = float(train["log_value"].median())
    # Cast away the categorical dtypes first: mapping a Categorical returns a
    # Categorical, which cannot then absorb the numeric fallbacks.
    pred = test["h3_8"].astype(str).map(cell).astype(float)
    fallback = test["municipality"].astype(str).map(town).astype(float)
    return pred.fillna(fallback).fillna(overall).to_numpy()


def out_of_fold_predictions(
    df: pd.DataFrame, n_splits: int = 5, seed: int = 42, leaky: bool = False
) -> pd.Series:
    """
    Predict every row from a model that never saw its neighbourhood.

    Each row is predicted by the fold in which it was held out, so the result is
    an honest, dataset-wide prediction suitable for residual analysis.
    """
    preds = np.full(len(df), np.nan)
    for train_idx, test_idx in spatial_block_kfold(df, n_splits=n_splits):
        _, y_pred = _fit_predict(df.iloc[train_idx], df.iloc[test_idx], leaky=leaky, seed=seed)
        preds[test_idx] = y_pred
    return pd.Series(preds, index=df.index, name="pred_log_value")


def quantile_intervals(
    df: pd.DataFrame, n_splits: int = 5, seed: int = 42, lower: float = 0.1, upper: float = 0.9
) -> pd.DataFrame:
    """
    Out-of-fold prediction intervals from quantile regression.

    A point estimate with a 71% median error is false precision. Fitting the 10th
    and 90th percentiles directly gives an interval the application can show, and
    holding it out spatially means the reported coverage is honest rather than
    the coverage on rows the model has already seen.
    """
    import lightgbm as lgb

    out = pd.DataFrame(index=df.index, columns=["lower", "median", "upper"], dtype=float)

    for train_idx, test_idx in spatial_block_kfold(df, n_splits=n_splits):
        train, test = df.iloc[train_idx], df.iloc[test_idx]
        y_train = train["log_value"].to_numpy()

        encoder = NeighbourhoodPriceEncoder().fit(train, y_train)
        X_train = _design_matrix(train, encoder.transform(train, y_train))
        X_test = _design_matrix(test, encoder.transform(test))[X_train.columns]

        for name, alpha in (("lower", lower), ("median", 0.5), ("upper", upper)):
            model = lgb.LGBMRegressor(
                objective="quantile",
                alpha=alpha,
                n_estimators=400,
                learning_rate=0.05,
                random_state=seed,
                verbosity=-1,
            )
            model.fit(X_train, y_train)
            out.iloc[test_idx, out.columns.get_loc(name)] = model.predict(X_test)

    out["actual"] = df["log_value"].to_numpy()
    out["covered"] = (out["actual"] >= out["lower"]) & (out["actual"] <= out["upper"])
    # Interval width as a multiplicative factor in rand, which is how a reader
    # will actually interpret it ("between R400k and R1.2m" is 3x wide).
    out["width_ratio"] = np.exp(out["upper"] - out["lower"])
    return out


def _fit_quantile_models(
    train: pd.DataFrame, seed: int, lower: float, upper: float
) -> tuple[NeighbourhoodPriceEncoder, dict[str, Any], list[str]]:
    """Fit the lower, median and upper estimators on one training frame."""
    import lightgbm as lgb

    y_train = train["log_value"].to_numpy()
    encoder = NeighbourhoodPriceEncoder().fit(train, y_train)
    X_train = _design_matrix(train, encoder.transform(train, y_train))

    models = {}
    for name, alpha in (("lower", lower), ("median", 0.5), ("upper", upper)):
        model = lgb.LGBMRegressor(
            objective="quantile",
            alpha=alpha,
            n_estimators=400,
            learning_rate=0.05,
            random_state=seed,
            verbosity=-1,
        )
        model.fit(X_train, y_train)
        models[name] = model
    return encoder, models, list(X_train.columns)


def _predict_bounds(
    models: dict[str, Any],
    encoder: NeighbourhoodPriceEncoder,
    frame: pd.DataFrame,
    columns: list[str],
    in_training: bool = False,
) -> dict[str, np.ndarray]:
    """Raw quantile predictions for a frame, in log space."""
    neighbourhood = (
        encoder.transform(frame, frame["log_value"].to_numpy())
        if in_training
        else encoder.transform(frame)
    )
    X = _design_matrix(frame, neighbourhood)[columns]
    return {name: model.predict(X) for name, model in models.items()}


def conformal_intervals(
    df: pd.DataFrame,
    n_splits: int = 5,
    seed: int = 42,
    alpha: float = DEFAULT_ALPHA,
    lower: float = 0.1,
    upper: float = 0.9,
    calibration_size: float = 0.25,
    group_column: str | None = None,
) -> tuple[pd.DataFrame, dict]:
    """
    Conformalised quantile intervals under nested spatial blocking.

    Three disjoint sets of H3 blocks per fold, which is the point of the whole
    exercise: the model trains on one set, the correction is learned on a second,
    and coverage is measured on a third. Calibration rows from blocks the model
    never saw are exchangeable with test rows from other unseen blocks, so the
    correction transfers and the guarantee holds where it is claimed.

    Each fold also calibrates a second way, on a random sample of its own
    training rows, because that is the mistake worth measuring rather than
    merely warning about: it is what "add conformal prediction" looks like when
    the spatial structure is ignored, and on this data it under-covers for
    exactly the reason the raw quantile models do. Both come from one fit, so
    the comparison differs only in which rows the correction was learned from.

    Returns the per-row frame and a summary comparing raw, in-sample-calibrated
    and spatially-calibrated coverage.
    """
    columns = ["lower", "median", "upper", "cal_lower", "cal_upper", "naive_lower", "naive_upper"]
    out = pd.DataFrame(index=df.index, columns=columns, dtype=float)
    corrections: list[dict] = []

    for fold, (rest_idx, test_idx) in enumerate(spatial_block_kfold(df, n_splits=n_splits)):
        rest, test = df.iloc[rest_idx], df.iloc[test_idx]

        # Split what is left by whole block, so the calibration rows sit in
        # neighbourhoods absent from training exactly as the test rows do.
        train_local, cal_local = spatial_holdout(
            rest["h3_8"], test_size=calibration_size, seed=seed + fold
        )
        train, cal = rest.iloc[train_local], rest.iloc[cal_local]

        encoder, models, feature_columns = _fit_quantile_models(train, seed, lower, upper)

        cal_bounds = _predict_bounds(models, encoder, cal, feature_columns)
        test_bounds = _predict_bounds(models, encoder, test, feature_columns)
        groups = cal[group_column].astype(str).to_numpy() if group_column else None
        test_groups = test[group_column].astype(str).to_numpy() if group_column else None

        spatial = calibrate(
            cal["log_value"].to_numpy(),
            cal_bounds["lower"],
            cal_bounds["upper"],
            alpha=alpha,
            groups=groups,
        )

        # The same models, calibrated on their own training rows instead.
        sample = train.sample(n=min(len(cal), len(train)), random_state=seed + fold)
        in_sample_bounds = _predict_bounds(
            models, encoder, sample, feature_columns, in_training=True
        )
        in_sample = calibrate(
            sample["log_value"].to_numpy(),
            in_sample_bounds["lower"],
            in_sample_bounds["upper"],
            alpha=alpha,
        )

        cal_low, cal_high = spatial.apply(
            test_bounds["lower"], test_bounds["upper"], groups=test_groups
        )
        naive_low, naive_high = in_sample.apply(test_bounds["lower"], test_bounds["upper"])

        positions = [out.columns.get_loc(c) for c in columns]
        for position, values in zip(
            positions,
            [
                test_bounds["lower"],
                test_bounds["median"],
                test_bounds["upper"],
                cal_low,
                cal_high,
                naive_low,
                naive_high,
            ],
            strict=True,
        ):
            out.iloc[test_idx, position] = values

        corrections.append(
            {
                "fold": fold,
                "train_rows": int(len(train)),
                "calibration_rows": int(len(cal)),
                "test_rows": int(len(test)),
                "spatial_correction": round(spatial.correction, 4),
                "in_sample_correction": round(in_sample.correction, 4),
                "group_corrections": {k: round(v, 4) for k, v in spatial.group_corrections.items()},
                "pooled_groups": list(spatial.pooled_groups),
            }
        )
        logger.info(
            "fold %d: spatial correction %.4f, in-sample %.4f",
            fold,
            spatial.correction,
            in_sample.correction,
        )

    out["actual"] = df["log_value"].to_numpy()
    out["covered"] = (out["actual"] >= out["cal_lower"]) & (out["actual"] <= out["cal_upper"])
    out["width_ratio"] = np.exp(out["cal_upper"] - out["cal_lower"])

    actual = out["actual"].to_numpy()
    group_values = df[group_column].astype(str).to_numpy() if group_column else None
    summary = {
        "nominal": round(1.0 - alpha, 4),
        "method": "conformalised_quantile_regression",
        "calibration": "spatial_blocks_held_out_of_training",
        "folds": n_splits,
        # The interval the application used to serve: quantile regression, no
        # correction. The figure this work exists to move.
        "raw_quantile": coverage_report(
            actual, out["lower"].to_numpy(), out["upper"].to_numpy(), group_values, alpha
        ),
        # Conformal done without regard for space — the plausible mistake.
        "calibrated_in_sample": coverage_report(
            actual,
            out["naive_lower"].to_numpy(),
            out["naive_upper"].to_numpy(),
            group_values,
            alpha,
        ),
        "calibrated_spatially": coverage_report(
            actual, out["cal_lower"].to_numpy(), out["cal_upper"].to_numpy(), group_values, alpha
        ),
        "per_fold": corrections,
    }

    # The correction the API serves.
    #
    # Each fold's correction is learned from that fold's calibration blocks
    # alone, which is what makes `calibrated_spatially` above an honest held-out
    # figure — measured on blocks that were in neither the training nor the
    # calibration set. For serving, the same quantity is wanted but estimated as
    # precisely as possible, so it is taken from every out-of-fold row at once:
    # each row's raw bounds come from a model that never saw its neighbourhood,
    # so the pooled scores answer exactly "how wrong is this interval in an
    # unseen neighbourhood", over the whole dataset rather than a fifth of it.
    #
    # The coverage this pooled correction achieves on the same rows is reported
    # too, and it is mildly optimistic — one scalar fitted and measured on the
    # same data. With millions of rows and a single parameter the optimism is
    # negligible, but `calibrated_spatially` is the figure to quote, and it is
    # the one the served model carries.
    serving = calibrate(
        actual,
        out["lower"].to_numpy(),
        out["upper"].to_numpy(),
        alpha=alpha,
        groups=group_values,
    )
    pooled_low, pooled_high = serving.apply(
        out["lower"].to_numpy(), out["upper"].to_numpy(), groups=group_values
    )
    summary["serving"] = {
        "alpha": round(float(alpha), 4),
        "correction": round(serving.correction, 4),
        "group_column": group_column,
        "group_corrections": {k: round(v, 4) for k, v in serving.group_corrections.items()},
        "group_counts": serving.group_counts,
        "pooled_groups": list(serving.pooled_groups),
        "calibration_rows": serving.n,
        "coverage_on_calibration_rows": coverage_report(
            actual, pooled_low, pooled_high, group_values, alpha
        ),
    }
    return out, summary


def run_evaluation(
    db: Session,
    n_splits: int = 5,
    seed: int = 42,
    df: pd.DataFrame | None = None,
    country: str = DEFAULT_COUNTRY,
) -> tuple[EvaluationReport, pd.DataFrame]:
    """
    Score the same model under each split strategy.

    Returns the report and the frame it was computed from, so callers can reuse
    the loaded data for residual analysis without a second query.
    """
    if df is None:
        df = load_evaluation_frame(db, country=country)

    report = EvaluationReport()
    strategies = {
        "random_kfold": lambda: random_kfold(df, n_splits=n_splits, seed=seed),
        "spatial_block": lambda: spatial_block_kfold(df, n_splits=n_splits),
        "cross_town": lambda: cross_town_splits(df),
        "temporal": lambda: temporal_splits(
            df, n_splits=n_splits, last_test_year=last_complete_year(df)
        ),
    }

    # Not every dataset has a usable time axis: South Africa holds one roll year
    # per municipality, so no property has two observations and a temporal fold
    # has nothing to train on. Skipping with the reason in the log is the choice
    # the growth index makes for the same data — better than a fabricated row,
    # and better than failing the whole report over one strategy.
    #
    # Only NotEnoughPeriodsError is caught. A missing `sale_year` would raise
    # KeyError, and that is a bug worth crashing on rather than skipping past:
    # the column is in NUMERIC_FEATURES, so a frame without it could not have
    # been scored under any of the other three either.
    try:
        next(iter(strategies["temporal"]()))
    except NotEnoughPeriodsError as reason:
        logger.info("temporal evaluation skipped: %s", reason)
        del strategies["temporal"]

    for strategy_name, make_splits in strategies.items():
        for train_idx, test_idx in make_splits():
            train, test = df.iloc[train_idx], df.iloc[test_idx]

            y_true, y_pred = _fit_predict(train, test, leaky=False, seed=seed)
            report.add(strategy=strategy_name, model="lightgbm", **_score(y_true, y_pred))

            report.add(
                strategy=strategy_name,
                model="baseline_cell_median",
                **_score(test["log_value"].to_numpy(), _baseline_predict(train, test)),
            )

        logger.info("%s complete", strategy_name)

    # The headline comparison: identical model and split, leaky features only.
    for train_idx, test_idx in random_kfold(df, n_splits=n_splits, seed=seed):
        train, test = df.iloc[train_idx], df.iloc[test_idx]
        y_true, y_pred = _fit_predict(train, test, leaky=True, seed=seed)
        report.add(
            strategy="random_kfold", model="lightgbm_leaky_features", **_score(y_true, y_pred)
        )

    return report, df
