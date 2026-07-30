import logging

import pandas as pd
from app.infrastructure.analytics import analytics
from app.infrastructure.pipelines.base import BasePipeline
from sqlalchemy import text

logger = logging.getLogger(__name__)


class AnalyticsRefreshPipeline(BasePipeline):
    """Refresh DuckDB materialized views from PostgreSQL and Parquet files.

    This pipeline runs periodically to keep the analytics layer in sync
    with the operational database and feature store.
    """

    def extract(self) -> pd.DataFrame:
        tables = [
            "properties",
            "property_sales",
            "property_valuations",
            "rental_listings",
            "suburbs",
            "municipalities",
            "amenities",
            "crime_records",
            "economic_indicators",
        ]
        counts = {}
        for table in tables:
            try:
                c = self.db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar() or 0
                counts[table] = c
            except Exception:
                counts[table] = 0
        return pd.DataFrame([counts])

    def transform(self, data: pd.DataFrame) -> dict:
        return {"action": "refresh"}

    def load(self, data: dict) -> int:
        analytics.refresh_feature_store()
        logger.info("Analytics refresh complete")
        return 1
