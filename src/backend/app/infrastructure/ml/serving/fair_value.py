"""
The recommender's fair-value reference: the evaluated model, fitted so that no
property is ever priced by a model that trained on it.

The recommender asks "is this property cheap for what it is?" of properties that
are themselves training rows — every South African roll entry, every recent UK
sale. A single model fitted on everything would be asked to price rows it has
memorised, and would call each one roughly fairly priced. So the training rows
are split into five folds *by property*, one model is fitted per fold on the other
four, and each property is always priced by the model for its own fold. A property
that was not in the training frame at all (sampled out, or sold after training) is
priced the same way, which is equally honest: its fold's model never saw it either.

Grouping by property rather than by sale matters in the UK, where one address can
sell twice in five years. A model that trained on the first sale would otherwise be
asked to price the second.

Measured against the H3-cell median of same-type properties this replaced, with both
references held out from the property being priced (see docs/ml/model-card.md):

    UK   median error 16.9% vs 23.2%, R² 0.760 vs 0.553, flagged implausible 1.9% vs 3.5%
    ZA   median error 19.3% vs 16.8%, R² 0.854 vs 0.676, flagged implausible 4.3% vs 6.4%

South Africa's typical error is slightly worse, but the recommender acts on the
extremes — the properties it calls cheapest — and there the model is the better
reference: its 2,000 best-value picks carry a median error of 85% against the cell
median's 112%.
"""

from __future__ import annotations

import logging
import zlib
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from ..evaluation.features import NeighbourhoodPriceEncoder
from ..evaluation.harness import (
    IMPUTED_FEATURES,
    _design_matrix,
    fit_honest_model,
    prepare_model_columns,
    prepare_target_and_categories,
)

logger = logging.getLogger(__name__)

MODEL_DIR = Path("data/models")
N_FOLDS = 5


def model_path(country: str) -> Path:
    return MODEL_DIR / f"fair_value_{country}.joblib"


def property_folds(property_ids: pd.Series, n_folds: int = N_FOLDS) -> np.ndarray:
    """
    A fixed fold per property, the same at training and at serving time.

    A checksum of the id rather than a random draw, so it needs no stored mapping
    and a property sampled out of training still has a fold whose model never saw it.
    """
    return np.array([zlib.crc32(str(pid).encode()) % n_folds for pid in property_ids], dtype=int)


@dataclass
class _Fold:
    encoder: NeighbourhoodPriceEncoder
    model: Any
    feature_columns: list[str]


@dataclass
class FairValueModel:
    country: str
    folds: list[_Fold] = field(default_factory=list)
    imputation_medians: dict[str, float] = field(default_factory=dict)
    # Held-out accuracy on the training rows, each priced by the fold that excluded it.
    held_out_metrics: dict[str, float] = field(default_factory=dict)
    trained_on_sales_since: str | None = None
    trained_at: str | None = None
    n_training_rows: int = 0

    # ------------------------------------------------------------------ train

    @classmethod
    def fit(
        cls, df: pd.DataFrame, country: str, since: date | None = None, seed: int = 42
    ) -> FairValueModel:
        fold_of = property_folds(df["property_id"])
        held_out = np.full(len(df), np.nan)
        folds = []
        for k in range(N_FOLDS):
            train, test = df[fold_of != k], df[fold_of == k]
            logger.info("%s fold %d: fitting on %d rows", country, k, len(train))
            encoder, model, columns = fit_honest_model(train, seed)
            # The encoder remembers its training index, which is dead weight here
            # (1.6m rows in the UK) and is never read after fitting.
            encoder.fitted_index_ = None
            fold = _Fold(encoder=encoder, model=model, feature_columns=columns)
            folds.append(fold)
            held_out[fold_of == k] = _predict_log(fold, test)

        return cls(
            country=country,
            folds=folds,
            imputation_medians={c: float(df[c].median()) for c in IMPUTED_FEATURES},
            held_out_metrics=_accuracy(held_out, df["log_value"].to_numpy()),
            trained_on_sales_since=since.isoformat() if since else None,
            trained_at=datetime.now(UTC).isoformat(),
            n_training_rows=len(df),
        )

    def save(self, path: Path | None = None) -> Path:
        path = path or model_path(self.country)
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)
        logger.info("saved %s fair-value model to %s", self.country, path)
        return path

    # ---------------------------------------------------------------- predict

    def predict(self, candidates: pd.DataFrame) -> pd.Series:
        """
        Fair value for each candidate row, in currency, aligned to its index.

        `candidates` carries the columns of the training query; it is derived here
        exactly as training rows are, by the same functions.
        """
        df = prepare_model_columns(prepare_target_and_categories(candidates.copy()))
        for column, median in self.imputation_medians.items():
            df[column] = df[column].fillna(median)
        fold_of = property_folds(df["property_id"])
        out = np.full(len(df), np.nan)
        for k, fold in enumerate(self.folds):
            rows = fold_of == k
            if rows.any():
                out[rows] = _predict_log(fold, df[rows])
        return pd.Series(np.exp(out), index=candidates.index)


def _predict_log(fold: _Fold, rows: pd.DataFrame) -> np.ndarray:
    # No target is passed to the encoder: these rows are never its own training rows.
    features = _design_matrix(rows, fold.encoder.transform(rows))[fold.feature_columns]
    return fold.model.predict(features)


def _accuracy(pred_log: np.ndarray, actual_log: np.ndarray) -> dict[str, float]:
    ratio = np.exp(pred_log - actual_log)
    residual = pred_log - actual_log
    return {
        "median_abs_pct_error": float(np.median(np.abs(ratio - 1))),
        "within_20pct": float(np.mean(np.abs(ratio - 1) <= 0.2)),
        "r2_log": float(1 - np.mean(residual**2) / np.var(actual_log)),
    }


_cache: dict[Path, tuple[float, FairValueModel]] = {}


def load_fair_value_model(country: str) -> FairValueModel | None:
    """The trained bundle for `country`, reloaded only when the file changes; None if absent."""
    path = model_path(country)
    if not path.exists():
        return None
    mtime = path.stat().st_mtime
    cached = _cache.get(path)
    if cached is None or cached[0] != mtime:
        _cache[path] = (mtime, joblib.load(path))
    return _cache[path][1]


__all__ = [
    "FairValueModel",
    "load_fair_value_model",
    "model_path",
    "property_folds",
]
