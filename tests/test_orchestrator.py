import pytest
from app.infrastructure.pipelines.base import BasePipeline
from app.infrastructure.pipelines.orchestrator import PipelineOrchestrator


class SimplePipeline(BasePipeline):
    def extract(self):
        return ["a", "b"]

    def transform(self, data):
        return [x.upper() for x in data]

    def load(self, data):
        return len(data)


def test_register_pipeline():
    orch = PipelineOrchestrator()
    orch.register("simple", SimplePipeline)
    assert "simple" in orch.pipelines


def test_get_pipeline():
    orch = PipelineOrchestrator()
    orch.register("simple", SimplePipeline)
    cls = orch.get_pipeline("simple")
    assert cls == SimplePipeline


def test_get_pipeline_not_found():
    orch = PipelineOrchestrator()
    with pytest.raises(KeyError, match="not found"):
        orch.get_pipeline("nonexistent")


def test_run_pipeline():
    orch = PipelineOrchestrator()
    orch.register("simple", SimplePipeline)
    result = orch.run("simple")
    assert result.success is True
    assert result.pipeline_name == "SimplePipeline"
    assert result.records_processed == 2


def test_run_nonexistent():
    orch = PipelineOrchestrator()
    with pytest.raises(KeyError):
        orch.run("nonexistent")


def test_run_all():
    orch = PipelineOrchestrator()
    orch.register("a", SimplePipeline)

    class AnotherPipeline(SimplePipeline):
        pass

    orch.register("b", AnotherPipeline)
    results = orch.run_all()
    assert "a" in results
    assert "b" in results
    assert results["a"].success is True
    assert results["b"].success is True


def test_run_all_with_failure():
    orch = PipelineOrchestrator()

    class FailingPipeline(BasePipeline):
        def extract(self):
            raise ValueError("fail")

        def transform(self, data):
            return data

        def load(self, data):
            return 0

    orch.register("good", SimplePipeline)
    orch.register("bad", FailingPipeline)
    results = orch.run_all()
    assert results["good"].success is True
    assert results["bad"].success is False
    assert "fail" in results["bad"].error


def test_get_history():
    orch = PipelineOrchestrator()
    orch.register("simple", SimplePipeline)
    orch.run("simple")
    history = orch.get_history()
    assert len(history) == 1
    assert history[0]["pipeline"] == "SimplePipeline"

    orch.run("simple")
    history = orch.get_history(limit=1)
    assert len(history) == 1


def test_empty_history():
    orch = PipelineOrchestrator()
    assert orch.get_history() == []
