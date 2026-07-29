import abc
import logging
import time
from datetime import datetime
from typing import Any, TypeVar

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

T = TypeVar("T")


class PipelineResult:
    def __init__(
        self,
        pipeline_name: str,
        success: bool,
        records_processed: int = 0,
        records_failed: int = 0,
        duration_seconds: float = 0.0,
        error: str | None = None,
        metadata: dict | None = None,
    ):
        self.pipeline_name = pipeline_name
        self.success = success
        self.records_processed = records_processed
        self.records_failed = records_failed
        self.duration_seconds = duration_seconds
        self.error = error
        self.metadata = metadata or {}
        self.timestamp = datetime.utcnow()

    def to_dict(self) -> dict:
        return {
            "pipeline": self.pipeline_name,
            "success": self.success,
            "records_processed": self.records_processed,
            "records_failed": self.records_failed,
            "duration_seconds": round(self.duration_seconds, 2),
            "error": self.error,
            "metadata": self.metadata,
            "timestamp": self.timestamp.isoformat(),
        }


class BasePipeline(abc.ABC):
    quality_suites: list[str] | None = None

    def __init__(self, db: Session | None = None):
        self.db = db
        self.name = self.__class__.__name__
        self.logger = logging.getLogger(self.name)

    @abc.abstractmethod
    def extract(self) -> Any:
        pass

    @abc.abstractmethod
    def transform(self, data: Any) -> Any:
        pass

    @abc.abstractmethod
    def load(self, data: Any) -> int:
        pass

    def validate(self, data: Any) -> bool:
        return True

    def pre_run(self):
        self.logger.info(f"Starting pipeline: {self.name}")

    def post_run(self, result: PipelineResult):
        if result.success:
            self.logger.info(
                f"Pipeline {self.name} completed: "
                f"{result.records_processed} records in {result.duration_seconds:.2f}s"
            )
            if self.quality_suites and self._transformed is not None:
                self._run_quality_checks(result)
        else:
            self.logger.error(
                f"Pipeline {self.name} failed: {result.error}"
            )

    def _run_quality_checks(self, result: PipelineResult):
        import pandas as _pd
        from app.infrastructure.quality.checker import DataQualityChecker as _DataQualityChecker

        transformed = self._transformed
        qc_checker = _DataQualityChecker(db=self.db)
        if isinstance(transformed, dict):
            for suite_name in self.quality_suites:
                df = transformed.get(suite_name) or transformed.get("data")
                if df is None:
                    continue
                if not isinstance(df, _pd.DataFrame):
                    df = df.to_pandas() if hasattr(df, "to_pandas") else _pd.DataFrame(df)
                if not df.empty:
                    self._validate_dataframe(df, suite_name, result, qc_checker)
        elif hasattr(transformed, "to_pandas"):
            df = transformed.to_pandas()
            if not df.empty:
                for suite_name in self.quality_suites:
                    self._validate_dataframe(df, suite_name, result, qc_checker)
        elif isinstance(transformed, _pd.DataFrame) and not transformed.empty:
            for suite_name in self.quality_suites:
                self._validate_dataframe(transformed, suite_name, result, qc_checker)

    def _validate_dataframe(self, df, suite_name: str, result: PipelineResult, checker):
        try:
            qc_result = checker.validate_dataframe(
                df=df,
                suite_name=suite_name,
                pipeline_name=self.name,
                meta={"records_processed": result.records_processed},
            )
            result.metadata.setdefault("quality_checks", []).append(qc_result)
            self.logger.info(
                f"Quality check '{suite_name}': {qc_result['successful']}/"
                f"{qc_result['total_expectations']} passed"
            )
        except Exception as e:
            self.logger.warning(f"Quality check '{suite_name}' failed: {e}")

    def run(self) -> PipelineResult:
        start = time.time()
        self.pre_run()
        self._transformed = None
        try:
            raw = self.extract()
            if not self.validate(raw):
                raise ValueError("Data validation failed")
            transformed = self.transform(raw)
            self._transformed = transformed
            records = self.load(transformed)
            duration = time.time() - start
            result = PipelineResult(
                pipeline_name=self.name,
                success=True,
                records_processed=records,
                duration_seconds=duration,
            )
        except Exception as e:
            duration = time.time() - start
            result = PipelineResult(
                pipeline_name=self.name,
                success=False,
                error=str(e),
                duration_seconds=duration,
            )
        self.post_run(result)
        return result
