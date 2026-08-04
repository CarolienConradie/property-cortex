import logging
import os
import warnings
from datetime import UTC, date, datetime
from typing import Any

import pandas as pd

os.environ["TQDM_DISABLE"] = "1"
warnings.filterwarnings("ignore", category=DeprecationWarning, module="great_expectations")

import great_expectations as gx  # noqa: E402
from app.infrastructure.db.models.data_quality import (  # noqa: E402
    DataQualityExpectationResult,
    DataQualityRun,
)
from app.infrastructure.quality.suites import SUITE_REGISTRY  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

logger = logging.getLogger(__name__)


def _json_safe(value: Any) -> Any:
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set):
        return [_json_safe(v) for v in value]
    return value


class DataQualityError(Exception):
    pass


class DataQualityChecker:
    def __init__(self, db: Session | None = None):
        self.db = db

    def validate_dataframe(
        self,
        df: pd.DataFrame,
        suite_name: str,
        pipeline_name: str | None = None,
        batch_id: str | None = None,
        meta: dict | None = None,
    ) -> dict:
        suite_fn = SUITE_REGISTRY.get(suite_name)
        if not suite_fn:
            available = list(SUITE_REGISTRY.keys())
            raise DataQualityError(f"Unknown suite: {suite_name}. Available: {available}")

        started_at = datetime.now(UTC)

        context = gx.get_context(mode="ephemeral")
        datasource = context.data_sources.add_pandas(f"quality_{suite_name}")
        asset = datasource.add_dataframe_asset(f"asset_{suite_name}")
        batch_request = asset.build_batch_request(options={"dataframe": df})
        validator = context.get_validator(batch_request=batch_request)

        suite_fn(validator)
        results = validator.validate()

        completed_at = datetime.now(UTC)

        total = len(results["results"])
        statistics = results.get("statistics", {})
        success_count = statistics.get("successful_expectations", 0)
        fail_count = statistics.get("unsuccessful_expectations", 0)
        success_pct = statistics.get("success_percent", 100.0)

        run_record = self._store_results(
            suite_name=suite_name,
            pipeline_name=pipeline_name,
            status="passed" if fail_count == 0 else "failed",
            started_at=started_at,
            completed_at=completed_at,
            total_expectations=total,
            successful_expectations=success_count,
            failed_expectations=fail_count,
            success_percent=success_pct,
            batch_id=batch_id,
            meta=meta,
            raw_results=results["results"],
        )

        return {
            "run_id": str(run_record.id) if hasattr(run_record, "id") else run_record.id,
            "suite_name": suite_name,
            "status": "passed" if fail_count == 0 else "failed",
            "total_expectations": total,
            "successful": success_count,
            "failed": fail_count,
            "success_percent": round(success_pct, 2),
            "started_at": started_at.isoformat(),
            "completed_at": completed_at.isoformat(),
            "duration_seconds": (completed_at - started_at).total_seconds(),
        }

    def _store_results(
        self,
        suite_name: str,
        pipeline_name: str | None,
        status: str,
        started_at: datetime,
        completed_at: datetime,
        total_expectations: int,
        successful_expectations: int,
        failed_expectations: int,
        success_percent: float,
        batch_id: str | None,
        meta: dict | None,
        raw_results: list[dict],
    ) -> DataQualityRun:
        if not self.db:
            dummy = DataQualityRun()
            dummy.id = "no-db"
            return dummy

        run = DataQualityRun(
            suite_name=suite_name,
            pipeline_name=pipeline_name,
            status=status,
            run_started_at=started_at,
            run_completed_at=completed_at,
            total_expectations=total_expectations,
            successful_expectations=successful_expectations,
            failed_expectations=failed_expectations,
            success_percent=success_percent,
            batch_id=batch_id,
            meta=_json_safe(meta),
        )
        self.db.add(run)
        self.db.flush()

        for r in raw_results:
            result_data = r.get("result", {})
            unexpected_count = result_data.get("unexpected_count")
            unexpected_percent = result_data.get("unexpected_percent")
            partial_unexpected = result_data.get("partial_unexpected_list")
            config = r.get("expectation_config", {})
            kwargs = config.get("kwargs", {})

            expectation_result = DataQualityExpectationResult(
                run_id=run.id,
                expectation_type=config.get("type", "unknown"),
                column=kwargs.get("column"),
                kwargs=_json_safe(kwargs),
                result=_json_safe(result_data),
                success=r.get("success", False),
                unexpected_count=unexpected_count,
                unexpected_percent=unexpected_percent,
                partial_unexpected_list=_json_safe(partial_unexpected),
            )
            self.db.add(expectation_result)

        self.db.commit()
        logger.info(
            f"Stored quality run '{suite_name}': "
            f"{successful_expectations}/{total_expectations} passed ({success_percent:.1f}%)"
        )

        from app.core.events import log_event

        log_event(
            "success" if status == "passed" else "warning",
            "data-quality",
            f"Suite '{suite_name}' {status} ({success_percent:.0f}% of expectations)",
        )
        return run
