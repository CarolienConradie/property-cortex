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
from optuna.samplers import TPESampler
from sqlalchemy import text
from sqlalchemy.orm import Session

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
        """
        )
        df = pd.read_sql(sql, self.db.bind)
        logger.info(f"Loaded {len(df)} records with {len(df.columns)} columns")

        if len(df) < min_target_count:
            raise ValueError(
                f"Insufficient training data: {len(df)} records (need >= {min_target_count}). "
                "Run feature engineering and valuation roll pipelines first."
            )

        y = df["market_value"].astype(float)
        feature_df = df[FEATURE_COLUMNS].copy()

        for col in CATEGORICAL_COLUMNS:
            if col in feature_df.columns:
                le = LabelEncoder()
                feature_df[col] = feature_df[col].fillna("unknown").astype(str)
                feature_df[col] = le.fit_transform(feature_df[col])
                self.label_encoders[col] = le

        feature_df = feature_df.fillna(feature_df.median(numeric_only=True))
        self.feature_names = list(feature_df.columns)
        logger.info(f"Feature matrix: {feature_df.shape}")
        return feature_df, y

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

        split_idx = int(len(X) * (1 - test_size))
        X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
        y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]

        val_split = int(len(X_train) * (1 - val_size))
        X_train_final, X_val = X_train.iloc[:val_split], X_train.iloc[val_split:]
        y_train_final, y_val = y_train.iloc[:val_split], y_train.iloc[val_split:]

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
