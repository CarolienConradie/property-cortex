import pickle
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
from app.infrastructure.db.models.analytics import MLPrediction
from app.infrastructure.db.models.property import Property
from sqlalchemy import text
from sqlalchemy.orm import Session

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
    "property_type",
    "condition",
    "zoning",
]

CATEGORICAL_FEATURES = {"property_type", "condition", "zoning"}
NUMERIC_FEATURES = [c for c in FEATURE_COLUMNS if c not in CATEGORICAL_FEATURES]


class PredictionService:
    def __init__(self, db: Session):
        self.db = db
        self.models_dir = self._resolve_models_dir()
        self._ensemble_cache: dict | None = None

    @staticmethod
    def _resolve_models_dir() -> Path:
        """Find the trained model artifacts regardless of the process CWD.

        Training writes to ``src/backend/data/models`` but the API serves from
        the repo root, so a plain relative ``data/models`` misses them. Prefer
        whichever candidate actually contains the ensemble.
        """
        candidates = [
            Path("data/models"),  # CWD-relative (repo root or src/backend)
            Path(__file__).resolve().parents[4] / "data" / "models",  # src/backend/data/models
        ]
        for candidate in candidates:
            if (candidate / "ensemble_valuation_v1.pkl").exists():
                return candidate
        return candidates[0]

    def _load_ensemble(self) -> dict | None:
        if self._ensemble_cache is not None:
            return self._ensemble_cache
        model_path = self.models_dir / "ensemble_valuation_v1.pkl"
        if not model_path.exists():
            return None
        with open(model_path, "rb") as f:
            data = pickle.load(f)
        self._ensemble_cache = data
        return data

    def _compute_features(self, property_id: uuid.UUID) -> dict[str, Any]:
        sql = text(
            """
            SELECT
                p.property_type, p.condition, p.zoning,
                p.erf_size_sq_m, p.floor_area_sq_m,
                p.bedrooms, p.bathrooms, p.parking, p.garage,
                p.has_pool, p.has_security, p.has_fibre,
                p.has_solar, p.has_inverter, p.year_built,
                fs.distance_nearest_school_m, fs.distance_nearest_hospital_m,
                fs.distance_nearest_restaurant_m, fs.distance_nearest_supermarket_m,
                fs.distance_nearest_bank_m, fs.distance_nearest_gym_m,
                fs.distance_nearest_beach_m, fs.distance_nearest_transit_m,
                fs.school_count_1km, fs.restaurant_count_1km, fs.amenity_count_500m,
                fs.suburb_avg_price_2yr, fs.h3_avg_price_2yr, fs.suburb_avg_rent,
                fs.crime_count_1yr, fs.amenity_density,
                fs.avg_repo_rate_3m, fs.avg_cpi_12m
            FROM properties p
            LEFT JOIN feature_store fs ON fs.property_id = p.id
            WHERE p.id = :pid
        """
        )
        row = self.db.execute(sql, {"pid": property_id}).mappings().first()
        if not row:
            raise ValueError(f"Property {property_id} not found")
        features = {}
        for col in FEATURE_COLUMNS:
            val = row[col]
            if val is None:
                features[col] = 0.0 if col in NUMERIC_FEATURES else "unknown"
            elif col in CATEGORICAL_FEATURES:
                features[col] = str(val)
            else:
                features[col] = float(val)
        return features

    def _encode_features(self, features: dict, ensemble: dict) -> np.ndarray:
        label_encoders = ensemble.get("label_encoders", {})
        feature_names = ensemble.get("feature_names", [])
        if not feature_names:
            feature_names = FEATURE_COLUMNS

        vector = []
        for col in feature_names:
            raw = features.get(col, 0.0)
            if col in label_encoders:
                le = label_encoders[col]
                try:
                    val = int(le.transform([str(raw)])[0])
                except (ValueError, TypeError):
                    val = 0
                vector.append(val)
            else:
                vector.append(float(raw) if raw is not None else 0.0)
        return np.array([vector])

    def predict(
        self,
        property_id: uuid.UUID,
        model_name: str = "ensemble_valuation_v1",
    ) -> dict:
        features = self._compute_features(property_id)
        ensemble = self._load_ensemble()

        if ensemble is not None and ensemble.get("models"):
            models = ensemble["models"]
            weights = ensemble.get("weights", {})
            feature_array = self._encode_features(features, ensemble)

            weighted_value = 0.0
            total_weight = 0.0
            all_preds = {}
            for name, model in models.items():
                pred = float(model.predict(feature_array)[0])
                all_preds[name] = pred
                w = weights.get(name, 1.0 / max(len(models), 1))
                weighted_value += w * pred
                total_weight += w

            if total_weight > 0:
                weighted_value /= total_weight
            predicted_value = weighted_value
            confidence = 0.75
            lower = predicted_value * 0.85
            upper = predicted_value * 1.15

            shap_values = self._compute_ensemble_shap(
                models, feature_array, features, feature_array.shape[1]
            )
            feature_importance = self._compute_ensemble_importance(models, feature_array.shape[1])
        else:
            predicted_value = self._heuristic_valuation(features)
            confidence = 0.5
            lower = predicted_value * 0.8
            upper = predicted_value * 1.2
            shap_values = None
            feature_importance = {k: 1.0 / len(features) for k in features}

        prediction_record = MLPrediction(
            property_id=property_id,
            model_name=model_name,
            prediction_type="valuation",
            prediction_value=Decimal(str(predicted_value)),
            lower_bound=Decimal(str(lower)),
            upper_bound=Decimal(str(upper)),
            confidence_level=confidence,
            features_json=features,
            shap_values=shap_values,
            feature_importance=feature_importance,
            prediction_date=date.today(),
            model_version="0.1.0",
        )
        self.db.add(prediction_record)
        self.db.commit()

        from app.core.events import log_event

        log_event(
            "info",
            "ml",
            f"{model_name} predicted R{predicted_value:,.0f} for a property",
            context={"property_id": str(property_id), "confidence": confidence},
        )

        return {
            "property_id": str(property_id),
            "model_name": model_name,
            "predicted_value": round(predicted_value, 2),
            "lower_bound": round(lower, 2),
            "upper_bound": round(upper, 2),
            "confidence_level": confidence,
            "top_features": (
                dict(sorted(feature_importance.items(), key=lambda x: abs(x[1]), reverse=True)[:5])
                if feature_importance
                else None
            ),
            "shap_base_value": float(np.mean(list(shap_values.values()))) if shap_values else None,
        }

    def _heuristic_valuation(self, features: dict) -> float:
        base_value = 500000
        adjustments = {
            "bedrooms": 250000,
            "bathrooms": 150000,
            "parking": 100000,
            "garage": 80000,
            "has_pool": 200000,
            "has_security": 150000,
            "has_fibre": 50000,
            "has_solar": 100000,
        }
        erf = features.get("erf_size_sq_m", 0)
        floor = features.get("floor_area_sq_m", 0)
        if erf:
            base_value += erf * 500
        if floor:
            base_value += floor * 8000
        for feat, adj in adjustments.items():
            if features.get(feat):
                base_value += adj
        age = 2026 - features.get("year_built", 2000)
        base_value *= max(0.5, 1.0 - (age * 0.005))
        return base_value

    def _compute_ensemble_shap(self, models, feature_array, features, n_features) -> dict | None:
        try:
            import shap

            all_shap = {}
            for name, model in models.items():
                explainer = shap.TreeExplainer(model)
                vals = explainer.shap_values(feature_array)
                contribs = vals[0].tolist() if vals.ndim == 2 else vals.tolist()
                for i, col in enumerate(FEATURE_COLUMNS[:n_features]):
                    key = f"{name}_{col}"
                    all_shap[key] = round(contribs[i] if i < len(contribs) else 0, 2)
            return all_shap
        except Exception:
            return None

    def _compute_ensemble_importance(self, models, n_features) -> dict:
        importance = {}
        if not models:
            return {c: 1.0 / n_features for c in FEATURE_COLUMNS[:n_features]}
        for _name, model in models.items():
            if hasattr(model, "feature_importances_"):
                for i, imp in enumerate(model.feature_importances_):
                    if i < n_features:
                        col = FEATURE_COLUMNS[i]
                        importance[col] = importance.get(col, 0) + float(imp)
        n_models = len(models)
        if importance and n_models > 0:
            return {k: v / n_models for k, v in importance.items()}
        return {c: 1.0 / n_features for c in FEATURE_COLUMNS[:n_features]}

    def predict_rental(self, property_id: uuid.UUID) -> dict:
        features = self._compute_features(property_id)
        property_value = self._heuristic_valuation(features)
        monthly_rent = property_value * 0.008
        return {
            "property_id": str(property_id),
            "estimated_monthly_rent": round(monthly_rent, 2),
            "method": "percentage_of_value",
            "gross_yield": round((monthly_rent * 12 / property_value) * 100, 2),
            "confidence": 0.6,
        }

    def predict_appreciation(self, property_id: uuid.UUID, years: int = 5) -> dict:
        features = self._compute_features(property_id)
        current_value = self._heuristic_valuation(features)
        annual_rate = 0.06
        projections = []
        for year in range(1, years + 1):
            projected = current_value * (1 + annual_rate) ** year
            projections.append(
                {
                    "year": year,
                    "projected_value": round(projected, 2),
                    "lower_bound": round(projected * 0.85, 2),
                    "upper_bound": round(projected * 1.15, 2),
                }
            )
        return {
            "property_id": str(property_id),
            "current_estimate": round(current_value, 2),
            "annual_appreciation_rate": annual_rate,
            "projections": projections,
            "disclaimer": "Past performance is not indicative of future results.",
        }

    def find_similar(self, property_id: uuid.UUID, limit: int = 10) -> list[dict]:
        source = self.db.query(Property).filter(Property.id == property_id).first()
        if not source:
            return []

        sql = text(
            """
            SELECT id FROM properties
            WHERE id != :pid AND property_type = :ptype
            ORDER BY random()
            LIMIT :lim
        """
        )
        candidates = self.db.execute(
            sql, {"pid": property_id, "ptype": source.property_type, "lim": limit * 3}
        ).fetchall()

        similar = []
        for (cid,) in candidates:
            candidate = self.db.query(Property).filter(Property.id == cid).first()
            if not candidate:
                continue
            score = self._similarity_score(source, candidate)
            similar.append(
                {
                    "property_id": str(candidate.id),
                    "latitude": float(candidate.latitude),
                    "longitude": float(candidate.longitude),
                    "bedrooms": candidate.bedrooms,
                    "bathrooms": candidate.bathrooms,
                    "erf_size": float(candidate.erf_size_sq_m) if candidate.erf_size_sq_m else None,
                    "similarity_score": round(score, 3),
                }
            )

        similar.sort(key=lambda x: x["similarity_score"], reverse=True)
        return similar[:limit]

    def _similarity_score(self, a: Property, b: Property) -> float:
        score = 0.0
        if a.property_type == b.property_type:
            score += 0.25
        for attr in ["bedrooms", "bathrooms"]:
            av = getattr(a, attr)
            bv = getattr(b, attr)
            if av and bv:
                score += 0.15 * (1 - min(abs(av - bv) / max(av, bv, 1), 1))
        for attr in ["erf_size_sq_m", "floor_area_sq_m"]:
            av = float(getattr(a, attr) or 0)
            bv = float(getattr(b, attr) or 0)
            if av > 0 and bv > 0:
                score += 0.2 * (1 - min(abs(av - bv) / max(av, bv, 1), 1))
        return score
