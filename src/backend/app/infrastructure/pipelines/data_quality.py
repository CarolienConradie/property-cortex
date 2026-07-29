import logging

import pandas as pd
from app.infrastructure.pipelines.base import BasePipeline, PipelineResult
from app.infrastructure.quality.checker import DataQualityChecker
from app.infrastructure.quality.suites import get_suite_names
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

SUITE_TO_TABLE = {
    "property": "properties",
    "suburb": "suburbs",
    "crime": "crime_records",
    "economics": "economic_indicators",
    "census": "census_data",
    "valuation": "property_valuations",
    "sales": "property_sales",
    "osm": "amenities",
}

SUITE_TO_QUERY = {
    "feature_store": """
        SELECT * FROM feature_store
        ORDER BY created_at DESC
        LIMIT 10000
    """,
}


class DataQualityPipeline(BasePipeline):
    def __init__(self, db: Session, suite_names: list[str] | None = None):
        super().__init__(db)
        self.suite_names = suite_names or get_suite_names()
        self.checker = DataQualityChecker(db=db)

    def extract(self) -> dict:
        results = {}
        for suite_name in self.suite_names:
            if suite_name in SUITE_TO_QUERY:
                query = SUITE_TO_QUERY[suite_name]
            elif suite_name in SUITE_TO_TABLE:
                table = SUITE_TO_TABLE[suite_name]
                query = f"SELECT * FROM {table} ORDER BY created_at DESC LIMIT 10000"
            else:
                continue

            try:
                df = pd.read_sql(query, self.db.bind)
                results[suite_name] = df
                logger.info(f"Extracted {len(df)} rows from suite '{suite_name}'")
            except Exception as e:
                logger.warning(f"Could not extract data for suite '{suite_name}': {e}")
                results[suite_name] = pd.DataFrame()

        return results

    def transform(self, data: dict) -> dict:
        return data

    def load(self, data: dict) -> int:
        results = []
        for suite_name, df in data.items():
            if df.empty:
                logger.warning(f"Skipping validation for '{suite_name}': no data")
                continue

            result = self.checker.validate_dataframe(
                df=df,
                suite_name=suite_name,
                pipeline_name=self.name,
                meta={"row_count": len(df)},
            )
            results.append(result)
            logger.info(
                f"Validated '{suite_name}': {result['successful']}/{result['total_expectations']} passed "
                f"({result['success_percent']}%)"
            )

        self._result_summary = results
        return len(results)

    def post_run(self, result: PipelineResult):
        super().post_run(result)
        if hasattr(self, "_result_summary") and self._result_summary:
            result.metadata["quality_results"] = self._result_summary
            result.metadata["suites_validated"] = len(self._result_summary)
            result.metadata["suites"] = [r["suite_name"] for r in self._result_summary]
            passed = all(r["status"] == "passed" for r in self._result_summary)
            if not passed:
                result.metadata["quality_passed"] = False
                failed_suites = [r for r in self._result_summary if r["status"] == "failed"]
                result.metadata["failed_suites"] = [
                    {"suite": r["suite_name"], "failed": r["failed"]} for r in failed_suites
                ]
