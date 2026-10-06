import json
import logging
import pickle
from datetime import datetime
from pathlib import Path
from typing import Any

import mlflow
import numpy as np
import optuna
import pandas as pd
from app.infrastructure.ml.evaluation.splits import spatial_holdout
from optuna.samplers import TPESampler
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..evaluation.harness import COUNTRY_SOURCES

logger = logging.getLogger(__name__)

try:
    import xgboost as xgb
except ImportError:
    xgb = None

try:
    import lightgbm as lgb
except ImportError:
    lgb = None

try:
    from catboost import CatBoostRegressor
except ImportError:
    CatBoostRegressor = None

try:
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import LabelEncoder
except ImportError:
    mean_absolute_error = mean_squared_error = r2_score = None
    train_test_split = None
    LabelEncoder = None


# Only valuations carrying one of these provenance prefixes came from a real
# published source. scripts/seed.py writes synthetic rows for local demos, and
# training must never pick them up: a model fitted to a random generator reports
# a meaningless score with no way to tell from the outside.
#
# Derived from the same COUNTRY_SOURCES map the evaluation harness loads from,
# so the gate cannot drift from the thing it is gating. It used to be the single
# literal "valuation_roll_", which stopped being the right answer the moment UK
# sales arrived under "land_registry_" — the gate would have rejected every real
# UK row while still admitting nothing synthetic.
REAL_VALUATION_SOURCE_PATTERNS = tuple(sorted(COUNTRY_SOURCES.values()))

FEATURE_COLUMNS = [
    "erf_size_sq_m",
    "floor_area_sq_m",
    "bedrooms",
    "bathrooms",
    "parking",
    "garage",
    "has_pool",
    "has_security",
    "has_fibre",
    "has_solar",
    "has_inverter",
    "year_built",
    "distance_nearest_school_m",
    "distance_nearest_hospital_m",
    "distance_nearest_restaurant_m",
    "distance_nearest_supermarket_m",
    "distance_nearest_bank_m",
    "distance_nearest_gym_m",
    "distance_nearest_beach_m",
    "distance_nearest_transit_m",
    "school_count_1km",
    "restaurant_count_1km",
    "amenity_count_500m",
    "suburb_avg_price_2yr",
    "h3_avg_price_2yr",
    "suburb_avg_rent",
    "crime_count_1yr",
    "amenity_density",
    "avg_repo_rate_3m",
    "avg_cpi_12m",
]

CATEGORICAL_COLUMNS = ["property_type", "condition", "zoning"]


class EnsembleTrainer:
    def __init__(self, db: Session, models_dir: str | Path = "data/models"):
        self.db = db
        self.models_dir = Path(models_dir)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.best_params: dict[str, dict] = {}
        self.trained_models: dict[str, Any] = {}
        self.ensemble_weights: dict[str, float] = {}
        self.metrics: dict[str, dict] = {}
        self.feature_names: list[str] = []
        self.label_encoders: dict[str, LabelEncoder] = {}

    def load_training_data(self, min_target_count: int = 10) -> tuple[pd.DataFrame, pd.Series]:
        logger.info("Loading training data from feature store and valuation rolls...")
        sql = text(
            """
            SELECT
                p.id AS property_id,
                p.property_type,
                p.erf_size_sq_m,
                p.floor_area_sq_m,
                p.bedrooms,
                p.bathrooms,
                p.parking,
                p.garage,
                p.has_pool,
                p.has_security,
                p.has_fibre,
                p.has_solar,
                p.has_inverter,
                p.year_built,
                p.condition,
                p.zoning,
                p.h3_8,
                fs.distance_nearest_school_m,
                fs.distance_nearest_hospital_m,
                fs.distance_nearest_restaurant_m,
                fs.distance_nearest_supermarket_m,
                fs.distance_nearest_bank_m,
                fs.distance_nearest_gym_m,
                fs.distance_nearest_beach_m,
                fs.distance_nearest_transit_m,
                fs.school_count_1km,
                fs.restaurant_count_1km,
                fs.amenity_count_500m,
                fs.suburb_avg_price_2yr,
                fs.h3_avg_price_2yr,
                fs.suburb_avg_rent,
                fs.crime_count_1yr,
                fs.amenity_density,
                fs.avg_repo_rate_3m,
                fs.avg_cpi_12m,
                pv.market_value
            FROM properties p
            INNER JOIN property_valuations pv ON pv.property_id = p.id
            INNER JOIN feature_store fs ON fs.property_id = p.id
            WHERE pv.market_value IS NOT NULL AND pv.market_value > 0
              AND pv.source LIKE ANY(:real_source_patterns)
            ORDER BY p.id
        """
        )
        df = pd.read_sql(
            sql,
            self.db.bind,
            params={"real_source_patterns": list(REAL_VALUATION_SOURCE_PATTERNS)},
        )
        logger.info(f"Loaded {len(df)} records with {len(df.columns)} columns")

        if len(df) < min_target_count:
            raise ValueError(
                f"Insufficient real training data: {len(df)} records "
                f"(need >= {min_target_count}). Only valuations whose source starts with "
                f"{REAL_VALUATION_SOURCE_PATTERNS} are eligible, so the synthetic rows "
                "written by scripts/seed.py are deliberately excluded. Run the "
                "valuation_roll_* pipelines, then feature engineering, before training."
            )

        y = df["market_value"].astype(float)
        feature_df = df[FEATURE_COLUMNS].copy()

        # Categorical encoding and median imputation deliberately do NOT happen
        # here. Fitting them on the full frame lets test-set statistics reach the
        # training data; they are fitted on the training split instead, in
        # fit_preprocessor(). The spatial key rides along so the split can hold
        # out whole neighbourhoods rather than scattered rows.
        self.feature_names = list(feature_df.columns)
        self.spatial_keys_ = df["h3_8"]
        logger.info(f"Feature matrix: {feature_df.shape}")
        return feature_df, y

    def fit_preprocessor(self, X_train: pd.DataFrame) -> None:
        """Learn encodings and imputation values from the training split only."""
        self.label_encoders = {}
        for col in CATEGORICAL_COLUMNS:
            if col in X_train.columns:
                le = LabelEncoder()
                le.fit(X_train[col].fillna("unknown").astype(str))
                self.label_encoders[col] = le
        self.impute_values_ = X_train.drop(columns=CATEGORICAL_COLUMNS, errors="ignore").median(
            numeric_only=True
        )

    def apply_preprocessor(self, X: pd.DataFrame) -> pd.DataFrame:
        """Apply the training-fitted encodings to any split."""
        out = X.copy()
        for col, le in self.label_encoders.items():
            if col in out.columns:
                values = out[col].fillna("unknown").astype(str)
                # Categories absent from training map to a reserved bucket rather
                # than raising, which is what happens in production too.
                known = set(le.classes_)
                values = values.where(values.isin(known), le.classes_[0])
                out[col] = le.transform(values)
        return out.fillna(self.impute_values_)

    def tune_xgboost(self, X_train, y_train, X_val, y_val, n_trials: int = 50) -> dict:
        if xgb is None:
            raise ImportError("xgboost is not installed")

        def objective(trial):
            params = {
                "n_estimators": trial.suggest_int("n_estimators", 100, 2000, log=True),
                "max_depth": trial.suggest_int("max_depth", 3, 12),
                "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
                "subsample": trial.suggest_float("subsample", 0.5, 1.0),
                "colsample_bytree": trial.suggest_float("colsample_bytree", 0.3, 1.0),
                "gamma": trial.suggest_float("gamma", 0, 5),
                "reg_alpha": trial.suggest_float("reg_alpha", 1e-8, 10.0, log=True),
                "reg_lambda": trial.suggest_float("reg_lambda", 1e-8, 10.0, log=True),
                "min_child_weight": trial.suggest_int("min_child_weight", 1, 10),
                "random_state": 42,
                "verbosity": 0,
            }
            model = xgb.XGBRegressor(**params)
            model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)
            preds = model.predict(X_val)
            return float(mean_absolute_error(y_val, preds))

        logger.info(f"Tuning XGBoost with {n_trials} trials...")
        study = optuna.create_study(direction="minimize", sampler=TPESampler(seed=42))
        study.optimize(objective, n_trials=n_trials, show_progress_bar=False)
        logger.info(f"XGBoost best MAE: {study.best_value:.2f}")
        return study.best_params

    def tune_lightgbm(self, X_train, y_train, X_val, y_val, n_trials: int = 50) -> dict:
        if lgb is None:
            raise ImportError("lightgbm is not installed")

        def objective(trial):
            params = {
                "n_estimators": trial.suggest_int("n_estimators", 100, 2000, log=True),
                "max_depth": trial.suggest_int("max_depth", 3, 15),
                "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
                "subsample": trial.suggest_float("subsample", 0.5, 1.0),
                "colsample_bytree": trial.suggest_float("feature_fraction", 0.3, 1.0),
                "reg_alpha": trial.suggest_float("reg_alpha", 1e-8, 10.0, log=True),
                "reg_lambda": trial.suggest_float("reg_lambda", 1e-8, 10.0, log=True),
                "min_child_samples": trial.suggest_int("min_child_samples", 5, 50),
                "num_leaves": trial.suggest_int("num_leaves", 31, 256),
                "min_split_gain": trial.suggest_float("min_split_gain", 0, 1),
                "verbosity": -1,
                "random_state": 42,
            }
            model = lgb.LGBMRegressor(**params)
            model.fit(
                X_train, y_train, eval_set=[(X_val, y_val)], callbacks=[lgb.log_evaluation(0)]
            )
            preds = model.predict(X_val)
            return float(mean_absolute_error(y_val, preds))

        logger.info(f"Tuning LightGBM with {n_trials} trials...")
        study = optuna.create_study(direction="minimize", sampler=TPESampler(seed=42))
        study.optimize(objective, n_trials=n_trials, show_progress_bar=False)
        logger.info(f"LightGBM best MAE: {study.best_value:.2f}")
        return study.best_params

    def tune_catboost(self, X_train, y_train, X_val, y_val, n_trials: int = 50) -> dict:
        if CatBoostRegressor is None:
            raise ImportError("catboost is not installed")

        def objective(trial):
            params = {
                "iterations": trial.suggest_int("iterations", 200, 2000, log=True),
                "depth": trial.suggest_int("depth", 3, 10),
                "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
                "l2_leaf_reg": trial.suggest_float("l2_leaf_reg", 1e-8, 10.0, log=True),
                "border_count": trial.suggest_int("border_count", 32, 255),
                "subsample": trial.suggest_float("subsample", 0.5, 1.0),
                "random_strength": trial.suggest_float("random_strength", 1e-8, 10.0, log=True),
                "bagging_temperature": trial.suggest_float("bagging_temperature", 0, 1),
                "verbose": 0,
                "random_seed": 42,
            }
            model = CatBoostRegressor(**params)
            model.fit(X_train, y_train, eval_set=(X_val, y_val), verbose=False)
            preds = model.predict(X_val)
            return float(mean_absolute_error(y_val, preds))

        logger.info(f"Tuning CatBoost with {n_trials} trials...")
        study = optuna.create_study(direction="minimize", sampler=TPESampler(seed=42))
        study.optimize(objective, n_trials=n_trials, show_progress_bar=False)
        logger.info(f"CatBoost best MAE: {study.best_value:.2f}")
        return study.best_params

    def _compute_metrics(self, y_true, y_pred) -> dict:
        mae = float(mean_absolute_error(y_true, y_pred))
        mse = float(mean_squared_error(y_true, y_pred))
        rmse = float(np.sqrt(mse))
        r2 = float(r2_score(y_true, y_pred))
        mape = float(np.mean(np.abs((y_true - y_pred) / np.maximum(y_true, 1e-6))) * 100)
        return {
            "mae": round(mae, 2),
            "rmse": round(rmse, 2),
            "r2": round(r2, 4),
            "mape": round(mape, 2),
        }

    def train_ensemble(
        self,
        n_trials: int = 50,
        test_size: float = 0.2,
        val_size: float = 0.2,
        mlflow_experiment: str = "property_valuation",
    ) -> dict[str, Any]:
        X, y = self.load_training_data()

        # Property values are spatially autocorrelated, so a random or positional
        # split scatters near-identical neighbours across train and test and
        # reports a score the model cannot reproduce on a new neighbourhood.
        # Whole H3 blocks are held out instead. See ml/evaluation/splits.py for
        # the measured size of the difference.
        train_idx, test_idx = spatial_holdout(self.spatial_keys_, test_size=test_size)
        X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]

        inner_idx, val_idx = spatial_holdout(self.spatial_keys_.iloc[train_idx], test_size=val_size)
        X_train_final, X_val = X_train.iloc[inner_idx], X_train.iloc[val_idx]
        y_train_final, y_val = y_train.iloc[inner_idx], y_train.iloc[val_idx]

        # Fitted on the innermost training split only, then applied outward.
        self.fit_preprocessor(X_train_final)
        X_train_final = self.apply_preprocessor(X_train_final)
        X_val = self.apply_preprocessor(X_val)
        X_test = self.apply_preprocessor(X_test)

        logger.info(f"Data split: train={len(X_train_final)}, val={len(X_val)}, test={len(X_test)}")

        mlflow.set_experiment(mlflow_experiment)
        with mlflow.start_run(run_name=f"ensemble_{datetime.now():%Y%m%d_%H%M%S}") as run:
            mlflow.log_params({"n_trials": n_trials, "test_size": test_size, "val_size": val_size})
            mlflow.log_param("feature_count", X.shape[1])
            mlflow.log_param("feature_names", json.dumps(self.feature_names))

            model_configs = [
                ("xgboost", self.tune_xgboost, self._train_xgboost),
                ("lightgbm", self.tune_lightgbm, self._train_lightgbm),
                ("catboost", self.tune_catboost, self._train_catboost),
            ]

            val_preds = {}
            for name, tune_fn, train_fn in model_configs:
                logger.info(f"=== Tuning {name} ===")
                try:
                    best_params = tune_fn(
                        X_train_final, y_train_final, X_val, y_val, n_trials=n_trials
                    )
                    self.best_params[name] = best_params
                    mlflow.log_params({f"{name}_{k}": v for k, v in best_params.items()})

                    model = train_fn(X_train_final, y_train_final, X_val, y_val, best_params)
                    self.trained_models[name] = model

                    val_pred = model.predict(X_val)
                    val_preds[name] = val_pred
                    test_pred = model.predict(X_test)
                    metrics = self._compute_metrics(y_test, test_pred)
                    self.metrics[name] = metrics
                    logger.info(f"{name} test metrics: {metrics}")
                    mlflow.log_metrics({f"{name}_{k}": v for k, v in metrics.items()})
                except Exception as e:
                    logger.error(f"Failed to train {name}: {e}")
                    mlflow.log_param(f"{name}_error", str(e))

            if len(self.trained_models) > 0:
                weights = self._compute_ensemble_weights(val_preds, y_val)
                self.ensemble_weights = weights
                mlflow.log_params({f"ensemble_weight_{k}": round(v, 4) for k, v in weights.items()})

                ensemble_pred = self._predict_ensemble(val_preds, weights)
                ensemble_metrics = self._compute_metrics(y_val, ensemble_pred)
                self.metrics["ensemble"] = ensemble_metrics
                mlflow.log_metrics({f"ensemble_{k}": v for k, v in ensemble_metrics.items()})
                logger.info(f"Ensemble validation metrics: {ensemble_metrics}")

                test_preds_dict = {}
                for name, model in self.trained_models.items():
                    test_preds_dict[name] = model.predict(X_test)
                ensemble_test_pred = self._predict_ensemble(test_preds_dict, weights)
                ensemble_test_metrics = self._compute_metrics(y_test, ensemble_test_pred)
                self.metrics["ensemble_test"] = ensemble_test_metrics
                mlflow.log_metrics(
                    {f"ensemble_test_{k}": v for k, v in ensemble_test_metrics.items()}
                )
                logger.info(f"Ensemble test metrics: {ensemble_test_metrics}")

            mlflow.log_metric("training_records", len(X))
            run_id = run.info.run_id
            self._log_shap_summary(X_test, mlflow_experiment, run_id)

        self.save_models(mlflow_experiment=mlflow_experiment, run_id=run_id)
        return {"run_id": run_id, "metrics": self.metrics, "weights": self.ensemble_weights}

    def _predict_ensemble(
        self, preds: dict[str, np.ndarray], weights: dict[str, float]
    ) -> np.ndarray:
        weighted = np.zeros_like(list(preds.values())[0], dtype=float)
        total_weight = sum(weights.values())
        if total_weight == 0:
            return weighted
        for name, pred in preds.items():
            w = weights.get(name, 0) / total_weight
            weighted += w * pred
        return weighted

    def _compute_ensemble_weights(self, val_preds: dict, y_val) -> dict[str, float]:
        errors = {}
        for name, pred in val_preds.items():
            errors[name] = float(mean_absolute_error(y_val, pred))
        total_inv = sum(1.0 / max(e, 1e-10) for e in errors.values())
        return {name: (1.0 / max(errors[name], 1e-10)) / total_inv for name in val_preds}

    def _train_xgboost(self, X_train, y_train, X_val, y_val, params: dict) -> Any:
        model = xgb.XGBRegressor(**params, verbosity=0, random_state=42)
        model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)
        return model

    def _train_lightgbm(self, X_train, y_train, X_val, y_val, params: dict) -> Any:
        model = lgb.LGBMRegressor(**params, verbosity=-1, random_state=42)
        model.fit(X_train, y_train, eval_set=[(X_val, y_val)], callbacks=[lgb.log_evaluation(0)])
        return model

    def _train_catboost(self, X_train, y_train, X_val, y_val, params: dict) -> Any:
        model = CatBoostRegressor(**params, verbose=False, random_seed=42)
        model.fit(X_train, y_train, eval_set=(X_val, y_val), verbose=False)
        return model

    def _log_shap_summary(self, X_test: pd.DataFrame, experiment_name: str, run_id: str):
        try:
            import shap

            for name, model in self.trained_models.items():
                explainer = shap.TreeExplainer(model)
                shap_values = explainer.shap_values(X_test[:100])

                with mlflow.start_run(run_id=run_id):
                    fig = shap.summary_plot(shap_values, X_test[:100], show=False)
                    mlflow.log_figure(fig, f"shap_summary_{name}.png")
                    import matplotlib

                    matplotlib.pyplot.close()
        except Exception as e:
            logger.warning(f"SHAP summary logging failed: {e}")

    def save_models(self, mlflow_experiment: str = "", run_id: str = ""):
        if not self.trained_models:
            logger.warning("No trained models to save")
            return

        metadata = {
            "feature_names": self.feature_names,
            "ensemble_weights": self.ensemble_weights,
            "metrics": self.metrics,
            "best_params": self.best_params,
            "label_encoders": {k: v.classes_.tolist() for k, v in self.label_encoders.items()},
            "trained_at": datetime.now().isoformat(),
            "model_version": f"{datetime.now():%Y%m%d_%H%M%S}",
            "mlflow_experiment": mlflow_experiment,
            "mlflow_run_id": run_id,
        }

        ensemble_path = self.models_dir / "ensemble_valuation_v1.pkl"
        ensemble_data = {
            "models": self.trained_models,
            "weights": self.ensemble_weights,
            "metadata": metadata,
            "feature_names": self.feature_names,
            "label_encoders": self.label_encoders,
        }
        with open(ensemble_path, "wb") as f:
            pickle.dump(ensemble_data, f)
        logger.info(f"Ensemble model saved to {ensemble_path}")

        for name, model in self.trained_models.items():
            model_path = self.models_dir / f"{name}_valuation_v1.pkl"
            with open(model_path, "wb") as f:
                pickle.dump({"model": model, "metadata": metadata}, f)
            logger.info(f"Individual model saved to {model_path}")

        metadata_path = self.models_dir / "ensemble_valuation_v1_metadata.json"
        with open(metadata_path, "w") as f:
            clean_meta = {
                "feature_names": metadata["feature_names"],
                "ensemble_weights": {
                    k: round(v, 4) for k, v in metadata["ensemble_weights"].items()
                },
                "metrics": metadata["metrics"],
                "model_version": metadata["model_version"],
                "trained_at": metadata["trained_at"],
            }
            json.dump(clean_meta, f, indent=2)
        logger.info(f"Model metadata saved to {metadata_path}")

    def load_ensemble(self, path: str | Path | None = None) -> dict:
        load_path = Path(path) if path else self.models_dir / "ensemble_valuation_v1.pkl"
        if not load_path.exists():
            raise FileNotFoundError(f"Ensemble model not found at {load_path}")
        with open(load_path, "rb") as f:
            data = pickle.load(f)
        self.trained_models = data.get("models", {})
        self.ensemble_weights = data.get("weights", {})
        self.feature_names = data.get("feature_names", [])
        self.label_encoders = data.get("label_encoders", {})
        logger.info(f"Loaded ensemble from {load_path} ({len(self.trained_models)} models)")
        return data
