import logging

import pandas as pd
from app.infrastructure.ml.training.ensemble import EnsembleTrainer
from app.infrastructure.pipelines.base import BasePipeline
from sqlalchemy import text

logger = logging.getLogger(__name__)


class ModelTrainingPipeline(BasePipeline):
    """Train ensemble valuation model using feature store + valuation roll data."""

    def __init__(self, db):
        super().__init__(db)
        self.trainer = EnsembleTrainer(db)

    def extract(self) -> pd.DataFrame:
        sql = text(
            """
            SELECT COUNT(*) AS cnt
            FROM properties p
            INNER JOIN property_valuations pv ON pv.property_id = p.id
            INNER JOIN feature_store fs ON fs.property_id = p.id
            WHERE pv.market_value IS NOT NULL AND pv.market_value > 0
        """
        )
        result = self.db.execute(sql).scalar()
        logger.info(f"Found {result} records available for model training")
        return pd.DataFrame({"record_count": [result]})

    def transform(self, data: pd.DataFrame) -> dict:
        return {"action": "train"}

    def load(self, data: dict) -> int:
        result = self.trainer.train_ensemble(n_trials=50)
        logger.info(
            f"Ensemble test R²: {result['metrics'].get('ensemble_test', {}).get('r2', 'N/A')}"
        )
        return len(result.get("metrics", {}))
