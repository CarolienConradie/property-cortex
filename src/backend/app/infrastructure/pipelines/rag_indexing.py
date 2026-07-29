import logging

import pandas as pd
from sqlalchemy import text

from app.infrastructure.pipelines.base import BasePipeline
from app.infrastructure.rag import vector_store

logger = logging.getLogger(__name__)


class RAGIndexingPipeline(BasePipeline):
    """Index structured data into pgvector for AI Assistant RAG queries."""

    def extract(self) -> pd.DataFrame:
        counts = {}
        for table in ["properties", "suburbs", "economic_indicators"]:
            result = self.db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
            counts[table] = result or 0
        logger.info(f"Records available for indexing: {counts}")
        return pd.DataFrame([counts])

    def transform(self, data: pd.DataFrame) -> dict:
        return {"action": "index"}

    def load(self, data: dict) -> int:
        total = 0
        total += vector_store.index_properties(self.db)
        total += vector_store.index_suburbs(self.db)
        total += vector_store.index_market_data(self.db)
        logger.info(f"RAG indexing complete: {total} total documents")
        return total
