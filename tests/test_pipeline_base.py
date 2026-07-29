from datetime import datetime
from app.infrastructure.pipelines.base import BasePipeline, PipelineResult


class MockPipeline(BasePipeline):
    def extract(self):
        return [1, 2, 3]

    def transform(self, data):
        return [x * 2 for x in data]

    def load(self, data):
        return len(data)


class FailingPipeline(BasePipeline):
    def extract(self):
        raise ValueError("extract failed")

    def transform(self, data):
        return data

    def load(self, data):
        return 0


class FailingTransformPipeline(BasePipeline):
    def extract(self):
        return [1, 2, 3]

    def transform(self, data):
        raise ValueError("transform failed")

    def load(self, data):
        return 0


def test_pipeline_result_to_dict():
    result = PipelineResult(
        pipeline_name="test",
        success=True,
        records_processed=100,
        records_failed=2,
        duration_seconds=1.5,
        metadata={"source": "test"},
    )
    d = result.to_dict()
    assert d["pipeline"] == "test"
    assert d["success"] is True
    assert d["records_processed"] == 100
    assert d["duration_seconds"] == 1.5
    assert "timestamp" in d


def test_pipeline_result_defaults():
    result = PipelineResult(pipeline_name="test", success=True)
    assert result.records_processed == 0
    assert result.records_failed == 0
    assert result.duration_seconds == 0.0
    assert result.error is None
    assert result.metadata == {}


def test_mock_pipeline_run():
    pipeline = MockPipeline()
    result = pipeline.run()
    assert result.success is True
    assert result.records_processed == 3
    assert result.pipeline_name == "MockPipeline"
    assert result.duration_seconds > 0


def test_failing_pipeline_run():
    pipeline = FailingPipeline()
    result = pipeline.run()
    assert result.success is False
    assert "extract failed" in result.error


def test_failing_transform_pipeline_run():
    pipeline = FailingTransformPipeline()
    result = pipeline.run()
    assert result.success is False
    assert "transform failed" in result.error


def test_base_pipeline_pre_post_run():
    class LoggingPipeline(MockPipeline):
        def __init__(self):
            super().__init__()
            self.pre_called = False
            self.post_called = False

        def pre_run(self):
            self.pre_called = True

        def post_run(self, result):
            self.post_called = True

    pipeline = LoggingPipeline()
    pipeline.run()
    assert pipeline.pre_called is True
    assert pipeline.post_called is True


def test_pipeline_validate_override():
    class ValidatingPipeline(MockPipeline):
        def validate(self, data):
            return len(data) > 0

    pipeline = ValidatingPipeline()
    result = pipeline.run()
    assert result.success is True
    assert result.records_processed == 3
