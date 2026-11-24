"""
Serving wrapper for the valuation model that is actually evaluated.

The legacy `PredictionService` reads the `feature_store` table, which the
municipal valuation rolls never populate — the rolls carry land extent and use
category, not bedrooms and amenity distances. That path therefore cannot serve a
prediction for any real property.

This model serves the same estimator that `ml/evaluation` scores, so what the
application shows and what the model card reports are the same thing. It carries
its honest spatial-CV metrics with it, because a prediction shown without them
invites the reader to trust a number with a 70% median error.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..evaluation.conformal import Calibration
from ..evaluation.features import NeighbourhoodPriceEncoder
from ..evaluation.harness import (
    AMENITY_FEATURES,
    CATEGORICAL_FEATURES,
    COUNTRY_REGION_SQL,
    COUNTRY_SOURCES,
    DEFAULT_COUNTRY,
    ENVIRONMENT_FEATURES,
    NUMERIC_FEATURES,
    _design_matrix,
    add_derived_features,
    add_roll_category_features,
    load_evaluation_frame,
    prepare_price_paid_columns,
)
from . import staleness

logger = logging.getLogger(__name__)

MODEL_PATH = Path("data/models/valuation_serving.joblib")


class CountryMismatchError(RuntimeError):
    """Raised when a fitted model is asked to value another country's property."""


# Interval bounds, matching the quantiles reported in the evaluation harness.
LOWER_QUANTILE = 0.1
UPPER_QUANTILE = 0.9

# One property, shaped exactly like a row of the training frame.
#
# This used to end `AND v.source LIKE 'valuation_roll_%'`, South Africa's
# provenance prefix, hardcoded. UK rows carry `land_registry_complete`, so the
# query matched none of the 15.7m of them and every UK property answered 404
# while a trained UK model sat unused. The source pattern and the region
# expression now come from the same per-country maps the training query uses,
# so serving and training cannot disagree about what a country's data looks
# like.
SINGLE_PROPERTY_QUERY_TEMPLATE = """
    SELECT
        p.id AS property_id,
        p.sg_code_21,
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
    LEFT JOIN property_amenity_features af ON af.property_id = p.id
    LEFT JOIN property_environment_features ef ON ef.property_id = p.id
    LEFT JOIN property_building_features bf ON bf.property_id = p.id
    -- Build form, tenure and new-build status are part of the UK design matrix,
    -- so a served row has to offer the same columns the fitted model expects.
    LEFT JOIN price_paid_attributes pa ON pa.valuation_id = v.id
    WHERE p.id = :property_id
      AND v.source LIKE :source_pattern
      AND v.market_value > 0
    ORDER BY v.valuation_date DESC
    LIMIT 1
"""

COUNTRY_OF_PROPERTY = text("SELECT country_code FROM properties WHERE id = :property_id")


@dataclass
class ValuationModel:
    """A fitted median model, its interval bounds, and the encoder they share."""

    median_model: Any = None
    lower_model: Any = None
    upper_model: Any = None
    encoder: NeighbourhoodPriceEncoder | None = None
    feature_columns: list[str] = field(default_factory=list)
    honest_metrics: dict[str, float] = field(default_factory=dict)
    amenity_medians: dict[str, float] = field(default_factory=dict)
    trained_at: str | None = None
    n_training_rows: int = 0
    # Which country's data this was fitted on. A model fitted on one country's
    # prices will happily score another's and return a confident number in the
    # wrong currency and the wrong price regime — see `explain`.
    country: str | None = None
    # The conformal correction applied to the raw quantile bounds, measured
    # out-of-fold under spatial blocking (see ml/evaluation/conformal.py). None
    # on a model trained before calibration existed, or where the evaluation
    # artifact carried no conformal section: the interval is then served exactly
    # as it used to be, and `explain` says so rather than implying a guarantee.
    calibration: Calibration | None = None
    # The latest sale year in the training frame, and the measured drift curve
    # from the temporal evaluation. Age is reported against the data rather than
    # the fit date: a model refitted today on data ending in 2024 is two years
    # stale in the way that matters. None on an artifact trained before this.
    data_through: int | None = None
    horizon_bias: list[dict] | None = None

    # ------------------------------------------------------------------ train

    @classmethod
    def fit(
        cls,
        df: pd.DataFrame,
        honest_metrics: dict[str, float] | None = None,
        country: str | None = None,
        calibration: Calibration | None = None,
        horizon_bias: list[dict] | None = None,
    ):
        import lightgbm as lgb

        y = df["log_value"].to_numpy()
        encoder = NeighbourhoodPriceEncoder().fit(df, y)
        # Leave-one-out on the training frame, so no property contributes to the
        # neighbourhood feature used to predict itself.
        X = _design_matrix(df, encoder.transform(df, y))

        def _fit(objective: str, alpha: float | None):
            params: dict[str, Any] = {
                "n_estimators": 400,
                "learning_rate": 0.05,
                "num_leaves": 31,
                "min_child_samples": 20,
                "random_state": 42,
                "verbosity": -1,
            }
            if objective == "quantile":
                params |= {"objective": "quantile", "alpha": alpha}
            model = lgb.LGBMRegressor(**params)
            model.fit(X, y)
            return model

        logger.info("fitting median model on %d rows", len(df))
        median_model = _fit("regression", None)
        logger.info("fitting quantile models")
        lower_model = _fit("quantile", LOWER_QUANTILE)
        upper_model = _fit("quantile", UPPER_QUANTILE)

        return cls(
            amenity_medians={
                c: float(df[c].median()) for c in AMENITY_FEATURES + ENVIRONMENT_FEATURES if c in df
            },
            median_model=median_model,
            lower_model=lower_model,
            upper_model=upper_model,
            encoder=encoder,
            feature_columns=list(X.columns),
            honest_metrics=honest_metrics or {},
            trained_at=datetime.now(UTC).isoformat(),
            n_training_rows=len(df),
            country=country,
            calibration=calibration,
            data_through=(
                int(pd.to_datetime(df["valuation_date"]).dt.year.max())
                if "valuation_date" in df
                else None
            ),
            horizon_bias=horizon_bias,
        )

    def save(self, path: Path = MODEL_PATH) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)
        logger.info("saved model to %s", path)
        return path

    @classmethod
    def load(cls, path: Path = MODEL_PATH) -> ValuationModel:
        return joblib.load(path)

    # ---------------------------------------------------------------- predict

    def _row_frame(self, row: pd.Series) -> pd.DataFrame:
        df = pd.DataFrame([row])
        df["log_value"] = np.log(float(row["market_value"])) if row.get("market_value") else np.nan
        df["log_erf_size"] = (
            np.log(max(float(row["erf_size_sq_m"]), 1.0)) if row.get("erf_size_sq_m") else 0.0
        )
        # Before the categorical cast, from the raw label — as in training.
        df = add_roll_category_features(df)
        for col in CATEGORICAL_FEATURES:
            df[col] = df[col].fillna("unknown").astype(str).astype("category")
        # The same function training uses, so an unmatched UK sale is "unknown"
        # here too, and its new_build is NaN rather than an `object` None.
        df = prepare_price_paid_columns(df)
        # Same derivation as training, or the design matrix will not line up.
        df["sale_year"] = (
            pd.to_datetime(df["valuation_date"]).dt.year.astype(float)
            if "valuation_date" in df
            else float(datetime.now(UTC).year)
        )
        # The identical derivation the training frame uses, so a served row and a
        # trained row cannot disagree about what a feature means.
        df = add_derived_features(df)
        # A property with no amenity features yet (the table is built by a script)
        # falls back to the medians the model was fitted on.
        for column in AMENITY_FEATURES + ENVIRONMENT_FEATURES:
            if df[column].isna().all():
                df[column] = self.amenity_medians.get(column, 0.0)
        return df

    def _interval(
        self, raw_lower: float, raw_upper: float, lower: float, upper: float
    ) -> dict[str, Any]:
        """
        The served interval, saying which method produced it and what that
        method was measured to achieve.

        `nominal_coverage` is what the interval is built for and
        `measured_coverage` what it reached on held-out neighbourhoods. They
        were 0.80 and 0.64 before calibration. Both are returned either way,
        because a client that sees only the nominal figure cannot tell a
        guaranteed interval from a hopeful one.
        """
        interval: dict[str, Any] = {
            "lower": round(float(np.exp(lower)), 2),
            "upper": round(float(np.exp(upper)), 2),
            "nominal_coverage": round(UPPER_QUANTILE - LOWER_QUANTILE, 2),
        }
        if self.calibration is None:
            interval |= {
                "method": "quantile_regression",
                "calibrated": False,
                "measured_coverage": self.honest_metrics.get("interval_empirical_coverage"),
            }
            return interval

        interval |= {
            "method": "conformalised_quantile_regression",
            "calibrated": True,
            "measured_coverage": self.honest_metrics.get("interval_empirical_coverage"),
            # What calibration added, as a multiplier on the raw band. 1.0 would
            # mean the quantile models were already right.
            "widened_by": round(float(np.exp(upper - lower) / np.exp(raw_upper - raw_lower)), 3),
            "uncalibrated": {
                "lower": round(float(np.exp(raw_lower)), 2),
                "upper": round(float(np.exp(raw_upper)), 2),
            },
        }
        return interval

    def explain(self, row: pd.Series) -> dict[str, Any]:
        """
        Predict one property and attribute the prediction to its features.

        If the property carries a roll valuation it was part of training, so its
        neighbourhood feature is computed leave-one-out — otherwise the
        explanation would partly be the property explaining itself.
        """
        import shap

        # A model fitted on one country must never price another's property. It
        # does not fail when asked to: it returns a number. Serving the South
        # African model a UK sale produced a predicted value of 47,744 against a
        # recorded price of 191,000, with a point estimate below its own lower
        # bound — a wrong answer delivered with an interval around it, which is
        # worse than the 404 it replaced.
        # A model with no recorded country is refused too, rather than trusted.
        # Every model fitted before this field existed was a South African one,
        # and the artifact is rebuilt by a script and never committed, so
        # requiring it to say what it was fitted on costs a retrain and buys the
        # guarantee.
        row_country = row.get("country_code")
        if row_country and row_country != self.country:
            fitted_on = self.country or "an unrecorded country"
            raise CountryMismatchError(
                f"This model was fitted on {fitted_on} and cannot value a "
                f"{row_country} property. Train one with: PYTHONPATH=src/backend "
                f"python scripts/train_valuation_model.py --country {row_country}"
            )

        if self.encoder is None or self.median_model is None:
            # A ValuationModel() with no fitted estimator is a legitimate object
            # — joblib builds one before filling it in — but asking it to
            # predict used to raise AttributeError on None deep inside the
            # neighbourhood encoder, which says nothing about what went wrong.
            raise CountryMismatchError(
                "This model has not been fitted. Train one with: "
                "PYTHONPATH=src/backend python scripts/train_valuation_model.py "
                f"--country {row.get('country_code') or DEFAULT_COUNTRY}"
            )

        df = self._row_frame(row)
        # bool() around the whole expression: `and` returns the second operand,
        # which is a numpy.bool_ and not JSON-serialisable.
        in_training = bool(
            row.get("market_value") is not None and np.isfinite(df["log_value"].iloc[0])
        )
        neighbourhood = (
            self.encoder.transform(df, df["log_value"].to_numpy())
            if in_training
            else self.encoder.transform(df)
        )
        X = _design_matrix(df, neighbourhood)[self.feature_columns]

        median_log = float(self.median_model.predict(X)[0])
        raw_lower_log = float(self.lower_model.predict(X)[0])
        raw_upper_log = float(self.upper_model.predict(X)[0])

        # Widen the raw quantile band by the conformal correction. Uncalibrated,
        # these bounds measured 64% coverage at a nominal 80% — see the model
        # card — so serving them bare states a confidence the model does not
        # have. A build form with its own correction gets that one; anything
        # else, including a form absent from calibration, gets the pooled one.
        if self.calibration is not None:
            group = row.get("build_form") if self.calibration.group_corrections else None
            lower_arr, upper_arr = self.calibration.apply(
                np.array([raw_lower_log]),
                np.array([raw_upper_log]),
                groups=None if group is None else np.array([str(group)]),
            )
            lower_log, upper_log = float(lower_arr[0]), float(upper_arr[0])
        else:
            lower_log, upper_log = raw_lower_log, raw_upper_log

        explainer = shap.TreeExplainer(self.median_model)
        shap_values = explainer.shap_values(X)[0]
        base_value = float(explainer.expected_value)

        contributions = sorted(
            (
                {
                    "feature": name,
                    # SHAP is additive in log space; the rand effect of a single
                    # feature depends on the others, so the multiplier below is
                    # "how much this feature scales the estimate", not a rand amount.
                    "log_contribution": round(float(value), 4),
                    "multiplier": round(float(np.exp(value)), 3),
                    "value": _readable(X.iloc[0][name]),
                }
                for name, value in zip(self.feature_columns, shap_values, strict=True)
            ),
            key=lambda item: abs(item["log_contribution"]),
            reverse=True,
        )

        actual = float(row["market_value"]) if row.get("market_value") else None
        predicted = float(np.exp(median_log))

        return {
            "property_id": str(row["property_id"]),
            "municipality": str(row["municipality"]),
            "predicted_value": round(predicted, 2),
            "interval": self._interval(raw_lower_log, raw_upper_log, lower_log, upper_log),
            "roll_value": actual,
            "ratio_to_roll": round(predicted / actual, 3) if actual else None,
            "neighbourhood_leave_one_out": in_training,
            "explanation": {
                "base_log_value": round(base_value, 4),
                "base_value": round(float(np.exp(base_value)), 2),
                "contributions": contributions,
            },
            "model": {
                "trained_at": self.trained_at,
                "training_rows": self.n_training_rows,
                # How far past its training data this prediction reaches, and
                # what the temporal evaluation measures that to cost. Nothing
                # retrains this model on a schedule, so saying so is the
                # mitigation — see ml/serving/staleness.py.
                "staleness": staleness.describe(
                    self.trained_at,
                    getattr(self, "data_through", None),
                    getattr(self, "horizon_bias", None),
                ),
                # Carried alongside every prediction on purpose.
                "honest_metrics": self.honest_metrics,
            },
        }


def _readable(value: Any) -> Any:
    if isinstance(value, float | np.floating):
        # A missing feature value is None, not NaN. FastAPI renders JSON with
        # allow_nan=False, so a single NaN turns the whole explanation into a 500
        # — and elevation is missing for every South African property, which made
        # this endpoint fail for all of them until it was caught.
        return round(float(value), 4) if np.isfinite(value) else None
    if isinstance(value, np.integer):
        return int(value)
    return str(value)


def load_property_row(db: Session, property_id, country: str | None = None) -> pd.Series | None:
    """
    The one property, or None when nothing priced it.

    `country` is read off the property itself unless given, because the caller
    is an HTTP handler holding only an id — and the provenance prefix that says
    which valuations are real differs per country.
    """
    if country is None:
        country = db.execute(COUNTRY_OF_PROPERTY, {"property_id": str(property_id)}).scalar()
    if country not in COUNTRY_SOURCES:
        # Either the property does not exist, or it belongs to a country this
        # build no longer models. Both are "nothing to serve" rather than errors.
        return None

    query = text(SINGLE_PROPERTY_QUERY_TEMPLATE.format(region_sql=COUNTRY_REGION_SQL[country]))
    df = pd.read_sql(
        query,
        db.bind,
        params={"property_id": str(property_id), "source_pattern": COUNTRY_SOURCES[country]},
    )
    if df.empty:
        return None
    df["market_value"] = df["market_value"].astype(float)
    df["erf_size_sq_m"] = df["erf_size_sq_m"].astype(float)
    return df.iloc[0]


def train_and_save(
    db: Session,
    honest_metrics: dict[str, float] | None = None,
    country: str = DEFAULT_COUNTRY,
    calibration: Calibration | None = None,
    horizon_bias: list[dict] | None = None,
) -> ValuationModel:
    df = load_evaluation_frame(db, country=country)
    model = ValuationModel.fit(
        df,
        honest_metrics=honest_metrics,
        country=country,
        calibration=calibration,
        horizon_bias=horizon_bias,
    )
    model.save()
    return model


def calibration_from_report(report: dict) -> Calibration | None:
    """
    Read the serving correction out of an evaluation artifact.

    The correction is measured out-of-fold under spatial blocking by
    `conformal_intervals`, not refitted here: this model is trained on every
    row, so it has no held-out rows of its own to calibrate on, and a correction
    taken from its own training rows would be close to zero — which is exactly
    the failure `calibrated_in_sample` records. Taking it from the folded
    measurement makes it mildly conservative for a model fitted on more data,
    which is the safe direction for an interval.

    Returns None for an artifact written before conformal calibration existed,
    so an old report degrades to the uncalibrated interval rather than failing.
    """
    serving = (report.get("conformal_intervals") or {}).get("serving")
    if not serving:
        return None
    return Calibration(
        alpha=float(serving["alpha"]),
        correction=float(serving["correction"]),
        n=int(serving["calibration_rows"]),
        group_corrections={
            k: float(v) for k, v in (serving.get("group_corrections") or {}).items()
        },
        group_counts={k: int(v) for k, v in (serving.get("group_counts") or {}).items()},
        pooled_groups=tuple(serving.get("pooled_groups") or ()),
    )


__all__ = [
    "COUNTRY_SOURCES",
    "CountryMismatchError",
    "MODEL_PATH",
    "NUMERIC_FEATURES",
    "ValuationModel",
    "calibration_from_report",
    "load_property_row",
    "train_and_save",
]
