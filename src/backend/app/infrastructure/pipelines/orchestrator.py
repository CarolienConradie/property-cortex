import logging

from app.infrastructure.db.base import SessionLocal
from app.infrastructure.pipelines.base import BasePipeline, PipelineResult

logger = logging.getLogger(__name__)


class PipelineOrchestrator:
    def __init__(self):
        self.pipelines: dict[str, BasePipeline] = {}
        self.history: list[PipelineResult] = []

    def register(self, name: str, pipeline_cls: type[BasePipeline]) -> None:
        self.pipelines[name] = pipeline_cls
        logger.info(f"Registered pipeline: {name}")

    def get_pipeline(self, name: str) -> BasePipeline:
        if name not in self.pipelines:
            raise KeyError(f"Pipeline '{name}' not found. Available: {list(self.pipelines.keys())}")
        return self.pipelines[name]

    def run(self, name: str) -> PipelineResult:
        pipeline = self.get_pipeline(name)
        db = SessionLocal()
        try:
            instance = pipeline(db=db)
            result = instance.run()
        finally:
            db.close()
        self.history.append(result)

        from app.core.events import log_event

        records = getattr(result, "records_processed", None)
        if result.success:
            detail = f" ({records:,} records)" if records else ""
            log_event("success", "etl", f"Pipeline '{name}' completed{detail}")
        else:
            log_event(
                "error", "etl", f"Pipeline '{name}' failed: {result.error or 'unknown error'}"
            )
        return result

    def run_all(self) -> dict[str, PipelineResult]:
        results = {}
        for name in self.pipelines:
            try:
                result = self.run(name)
                results[name] = result
            except Exception as e:
                logger.error(f"Pipeline {name} failed: {e}")
                results[name] = PipelineResult(
                    pipeline_name=name,
                    success=False,
                    error=str(e),
                )
        return results

    def get_history(self, limit: int = 20) -> list[dict]:
        return [r.to_dict() for r in self.history[-limit:]]


orchestrator = PipelineOrchestrator()
