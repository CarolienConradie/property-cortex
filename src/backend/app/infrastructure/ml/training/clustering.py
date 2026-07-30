import logging
import pickle
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from app.infrastructure.db.models.analytics import NeighbourhoodCluster
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

try:
    from sklearn.cluster import HDBSCAN, KMeans
    from sklearn.preprocessing import StandardScaler
except ImportError:
    KMeans = HDBSCAN = StandardScaler = None

CLUSTER_FEATURES = [
    "population",
    "avg_income",
    "amenity_count",
    "transit_count",
    "crime_count_total",
    "avg_erf_size_sq_m",
    "avg_floor_area_sq_m",
    "walk_score",
    "transit_score",
]

CLUSTER_NAMES = {
    0: "Affluent Suburban",
    1: "Urban Core",
    2: "Developing Peri-Urban",
    3: "Established Residential",
    4: "Rural/Farming",
    5: "Township/Informal",
    6: "Semi-Rural Transition",
    7: "Waterfront/High-Value",
    8: "Commercial Hub",
    9: "Industrial Zone",
}

CLUSTER_DESCRIPTIONS = {
    0: "High-income residential areas with large properties, good amenities, and low crime.",
    1: "Dense urban neighborhoods with high walkability, transit access, and mixed land use.",
    2: "Rapidly developing areas on urban fringes with growing infrastructure.",
    3: "Well-established middle-income suburbs with balanced amenities and transit.",
    4: "Agricultural and low-density rural areas with minimal amenities.",
    5: "High-density, lower-income areas with developing infrastructure.",
    6: "Transitional zones between urban and rural with moderate amenity access.",
    7: "Prime coastal or waterfront locations with premium property values.",
    8: "High-density commercial districts with maximum transit connectivity.",
    9: "Industrial and warehouse zones with low residential scores.",
}


class ClusteringTrainer:
    def __init__(self, db: Session, models_dir: str | Path = "data/models"):
        self.db = db
        self.models_dir = Path(models_dir)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.scaler: StandardScaler | None = None
        self.kmeans: KMeans | None = None
        self.hdbscan_model: HDBSCAN | None = None
        self.suburb_data: pd.DataFrame | None = None
        self.cluster_labels: dict[str, int] = {}

    def load_suburb_data(self) -> pd.DataFrame:
        logger.info("Loading suburb features for clustering...")
        sql = text(
            """
            SELECT
                s.code,
                COALESCE(s.population, 0) AS population,
                COALESCE(s.avg_income, 0) AS avg_income,
                COALESCE(s.walk_score, 0) AS walk_score,
                COALESCE(s.transit_score, 0) AS transit_score,
                COALESCE(a.amenity_count, 0) AS amenity_count,
                COALESCE(a.transit_count, 0) AS transit_count,
                COALESCE(a.crime_count_total, 0) AS crime_count_total,
                COALESCE(a.avg_erf_size_sq_m, 0) AS avg_erf_size_sq_m,
                COALESCE(a.avg_floor_area_sq_m, 0) AS avg_floor_area_sq_m
            FROM suburbs s
            LEFT JOIN (
                SELECT
                    suburb_code,
                    COUNT(*) AS amenity_count,
                    SUM(transit_count) AS transit_count,
                    SUM(crime_count_total) AS crime_count_total,
                    AVG(avg_erf_size_sq_m) AS avg_erf_size_sq_m,
                    AVG(avg_floor_area_sq_m) AS avg_floor_area_sq_m
                FROM (
                    SELECT
                        a.suburb_code,
                        0 AS transit_count,
                        0 AS crime_count_total,
                        0 AS avg_erf_size_sq_m,
                        0 AS avg_floor_area_sq_m
                    FROM amenities a
                    UNION ALL
                    SELECT
                        pt.suburb_code,
                        1 AS transit_count,
                        0 AS crime_count_total,
                        0 AS avg_erf_size_sq_m,
                        0 AS avg_floor_area_sq_m
                    FROM public_transport_stops pt
                    UNION ALL
                    SELECT
                        cr.suburb_code,
                        0 AS transit_count,
                        1 AS crime_count_total,
                        0 AS avg_erf_size_sq_m,
                        0 AS avg_floor_area_sq_m
                    FROM crime_records cr
                    UNION ALL
                    SELECT
                        p.suburb_code,
                        0 AS transit_count,
                        0 AS crime_count_total,
                        p.erf_size_sq_m AS avg_erf_size_sq_m,
                        p.floor_area_sq_m AS avg_floor_area_sq_m
                    FROM properties p
                ) sub
                GROUP BY suburb_code
            ) a ON a.suburb_code = s.code
            ORDER BY s.code
        """
        )
        rows = self.db.execute(sql).mappings().all()
        df = pd.DataFrame([dict(r) for r in rows])
        logger.info(f"Loaded {len(df)} suburb records for clustering")
        return df

    def train_kmeans(self, n_clusters: int = 8) -> dict[str, Any]:
        if KMeans is None:
            raise ImportError("scikit-learn is not installed")
        if self.suburb_data is None or self.suburb_data.empty:
            raise ValueError("No suburb data loaded. Call load_suburb_data() first.")

        features = self.suburb_data[CLUSTER_FEATURES].fillna(0)
        self.scaler = StandardScaler()
        scaled = self.scaler.fit_transform(features)

        logger.info(f"Running K-Means with k={n_clusters}...")
        self.kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
        labels = self.kmeans.fit_predict(scaled)

        self.cluster_labels = dict(zip(self.suburb_data["code"], labels.tolist(), strict=False))
        inertia = float(self.kmeans.inertia_)
        logger.info(f"K-Means inertia: {inertia:.2f}")

        return {
            "algorithm": "kmeans",
            "n_clusters": n_clusters,
            "inertia": round(inertia, 2),
            "silhouette_score": self._silhouette_score(scaled, labels),
            "cluster_counts": self._cluster_distribution(labels),
        }

    def train_hdbscan(self, min_cluster_size: int = 5, min_samples: int = 3) -> dict[str, Any]:
        if HDBSCAN is None:
            raise ImportError("scikit-learn is not installed (HDBSCAN)")
        if self.suburb_data is None or self.suburb_data.empty:
            raise ValueError("No suburb data loaded. Call load_suburb_data() first.")

        features = self.suburb_data[CLUSTER_FEATURES].fillna(0)
        self.scaler = StandardScaler()
        scaled = self.scaler.fit_transform(features)

        logger.info(f"Running HDBSCAN (min_cluster_size={min_cluster_size})...")
        self.hdbscan_model = HDBSCAN(min_cluster_size=min_cluster_size, min_samples=min_samples)
        labels = self.hdbscan_model.fit_predict(scaled)

        self.cluster_labels = dict(zip(self.suburb_data["code"], labels.tolist(), strict=False))
        n_clusters = len(set(labels) - {-1})
        n_noise = int((labels == -1).sum())
        logger.info(f"HDBSCAN: {n_clusters} clusters, {n_noise} noise points")

        return {
            "algorithm": "hdbscan",
            "n_clusters": n_clusters,
            "noise_points": n_noise,
            "min_cluster_size": min_cluster_size,
            "min_samples": min_samples,
        }

    def _silhouette_score(self, X, labels) -> float | None:
        try:
            from sklearn.metrics import silhouette_score

            n_unique = len(set(labels))
            if n_unique >= 2 and n_unique < len(labels):
                return round(float(silhouette_score(X, labels)), 4)
        except Exception:
            pass
        return None

    def _cluster_distribution(self, labels) -> dict[str, int]:
        unique, counts = np.unique(labels, return_counts=True)
        return {str(k): int(v) for k, v in zip(unique, counts, strict=False)}

    def save_clusters(self, algorithm: str = "kmeans") -> int:
        if not self.cluster_labels:
            raise ValueError("No cluster labels to save. Train a model first.")

        model_path = self.models_dir / f"neighbourhood_clusters_{algorithm}.pkl"
        model_data = {
            "algorithm": algorithm,
            "cluster_labels": self.cluster_labels,
            "scaler": self.scaler,
            "kmeans": self.kmeans if algorithm == "kmeans" else None,
            "hdbscan": self.hdbscan_model if algorithm == "hdbscan" else None,
            "features": CLUSTER_FEATURES,
            "trained_at": datetime.now().isoformat(),
        }
        with open(model_path, "wb") as f:
            pickle.dump(model_data, f)
        logger.info(f"Cluster model saved to {model_path}")

        self.db.query(NeighbourhoodCluster).delete()
        self.db.commit()

        label_values = list(self.cluster_labels.values())
        unique_labels = sorted(set(label_values))
        label_to_cluster_id = {lbl: i for i, lbl in enumerate(unique_labels)}

        count = 0
        for _code, label in self.cluster_labels.items():
            cluster_id = label_to_cluster_id[label]
            suburbs_in_cluster = [c for c, lbl in self.cluster_labels.items() if lbl == label]

            existing = (
                self.db.query(NeighbourhoodCluster)
                .filter(NeighbourhoodCluster.cluster_id == cluster_id)
                .first()
            )

            if not existing:
                centroid = self._compute_cluster_centroid(suburbs_in_cluster)
                record = NeighbourhoodCluster(
                    cluster_id=cluster_id,
                    cluster_name=CLUSTER_NAMES.get(
                        cluster_id % len(CLUSTER_NAMES), f"Cluster {cluster_id}"
                    ),
                    cluster_description=CLUSTER_DESCRIPTIONS.get(
                        cluster_id % len(CLUSTER_DESCRIPTIONS), ""
                    ),
                    centroid_lat=Decimal(str(centroid[0])) if centroid else Decimal("0"),
                    centroid_lon=Decimal(str(centroid[1])) if centroid else Decimal("0"),
                    suburbs=suburbs_in_cluster,
                    characteristics=self._compute_characteristics(suburbs_in_cluster),
                )
                self.db.add(record)
                count += 1

        self.db.commit()
        logger.info(f"Saved {count} cluster records for {len(self.cluster_labels)} suburbs")
        return count

    def _compute_cluster_centroid(self, suburb_codes: list[str]) -> tuple[float, float]:
        sql = text(
            """
            SELECT AVG(latitude)::numeric, AVG(longitude)::numeric
            FROM properties
            WHERE suburb_code = ANY(:codes)
            AND latitude IS NOT NULL AND longitude IS NOT NULL
        """
        )
        row = self.db.execute(sql, {"codes": suburb_codes[:100]}).fetchone()
        if row and row[0] and row[1]:
            return (float(row[0]), float(row[1]))
        return (0.0, 0.0)

    def _compute_characteristics(self, suburb_codes: list[str]) -> dict:
        if not suburb_codes:
            return {}
        codes = suburb_codes[:100]
        sql = text(
            """
            SELECT
                AVG(population)::numeric AS avg_population,
                AVG(avg_income)::numeric AS avg_income,
                AVG(walk_score)::numeric AS avg_walk_score,
                AVG(transit_score)::numeric AS avg_transit_score,
                COUNT(DISTINCT a.id)::integer AS total_amenities,
                COUNT(DISTINCT pt.id)::integer AS total_transit,
                AVG(p.erf_size_sq_m)::numeric AS avg_erf_size,
                AVG(p.floor_area_sq_m)::numeric AS avg_floor_area
            FROM suburbs s
            LEFT JOIN properties p ON p.suburb_code = s.code
            LEFT JOIN amenities a ON a.suburb_code = s.code
            LEFT JOIN public_transport_stops pt ON pt.suburb_code = s.code
            WHERE s.code = ANY(:codes)
        """
        )
        row = self.db.execute(sql, {"codes": codes}).mappings().first()
        if not row:
            return {}
        return {
            "avg_population": round(float(row["avg_population"] or 0), 1),
            "avg_income": round(float(row["avg_income"] or 0), 1),
            "avg_walk_score": round(float(row["avg_walk_score"] or 0), 1),
            "avg_transit_score": round(float(row["avg_transit_score"] or 0), 1),
            "total_amenities": int(row["total_amenities"] or 0),
            "total_transit_stops": int(row["total_transit"] or 0),
            "avg_erf_size_sq_m": round(float(row["avg_erf_size"] or 0), 1),
            "avg_floor_area_sq_m": round(float(row["avg_floor_area"] or 0), 1),
        }
