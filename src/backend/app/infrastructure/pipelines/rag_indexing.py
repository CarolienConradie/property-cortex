import logging

import pandas as pd
from app.infrastructure.pipelines.base import BasePipeline
from app.infrastructure.rag import vector_store
from sqlalchemy import text

logger = logging.getLogger(__name__)


class RAGIndexingPipeline(BasePipeline):
    """Index structured data into pgvector for AI Assistant RAG queries.

    Properties are the whole corpus. This pipeline also counted `suburbs` and
    `economic_indicators` and called `index_suburbs` and `index_market_data` —
    two tables migration 018 dropped and two functions that do not exist, so
    every run raised before it indexed anything.
    """

    def extract(self) -> pd.DataFrame:
        count = self.db.execute(text("SELECT COUNT(*) FROM properties")).scalar() or 0
        logger.info(f"Records available for indexing: {count} properties")
        return pd.DataFrame([{"properties": count}])

    def transform(self, data: pd.DataFrame) -> dict:
        return {"action": "index"}

    def load(self, data: dict) -> int:
        total = vector_store.index_properties(self.db)
        logger.info(f"RAG indexing complete: {total} total documents")
        return total
