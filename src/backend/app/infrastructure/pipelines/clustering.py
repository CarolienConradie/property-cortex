import logging

import pandas as pd
from sqlalchemy import text

from app.infrastructure.pipelines.base import BasePipeline
from app.infrastructure.ml.training.clustering import ClusteringTrainer

logger = logging.getLogger(__name__)


class NeighbourhoodClusteringPipeline(BasePipeline):
    """Cluster suburbs into neighbourhood types using K-Means + HDBSCAN."""

    def __init__(self, db, n_clusters: int = 8):
        super().__init__(db)
        self.trainer = ClusteringTrainer(db)
        self.n_clusters = n_clusters

    def extract(self) -> pd.DataFrame:
        result = self.db.execute(text(
            "SELECT COUNT(*) FROM suburbs"
        )).scalar()
        logger.info(f"Found {result} suburbs available for clustering")
        return pd.DataFrame({"suburb_count": [result]})

    def transform(self, data: pd.DataFrame) -> dict:
        return {"action": "cluster", "n_clusters": self.n_clusters}

    def load(self, data: dict) -> int:
        suburb_df = self.trainer.load_suburb_data()
        self.trainer.suburb_data = suburb_df

        kmeans_result = self.trainer.train_kmeans(n_clusters=self.n_clusters)
        logger.info(f"K-Means results: {kmeans_result}")

        cluster_count = self.trainer.save_clusters(algorithm="kmeans")
        logger.info(f"Saved {cluster_count} neighbourhood clusters")
        return cluster_count
