import uuid
from datetime import UTC, datetime

from app.infrastructure.db.base import Base
from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class DataQualityRun(Base):
    __tablename__ = "data_quality_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    suite_name: Mapped[str] = mapped_column(String(100), nullable=False)
    pipeline_name: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    run_started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    run_completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    total_expectations: Mapped[int] = mapped_column(Integer, default=0)
    successful_expectations: Mapped[int] = mapped_column(Integer, default=0)
    failed_expectations: Mapped[int] = mapped_column(Integer, default=0)
    success_percent: Mapped[float] = mapped_column(Float, default=100.0)
    batch_id: Mapped[str | None] = mapped_column(String(100))
    meta: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    results = relationship(
        "DataQualityExpectationResult", back_populates="run", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("idx_dq_run_suite", "suite_name"),
        Index("idx_dq_run_status", "status"),
        Index("idx_dq_run_created", "created_at"),
        Index("idx_dq_run_pipeline", "pipeline_name"),
    )


class DataQualityExpectationResult(Base):
    __tablename__ = "data_quality_expectation_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("data_quality_runs.id", ondelete="CASCADE")
    )
    expectation_type: Mapped[str] = mapped_column(String(200), nullable=False)
    column: Mapped[str | None] = mapped_column(String(200))
    kwargs: Mapped[dict | None] = mapped_column(JSON)
    result: Mapped[dict | None] = mapped_column(JSON)
    success: Mapped[bool] = mapped_column(default=False)
    unexpected_count: Mapped[int | None] = mapped_column(Integer)
    unexpected_percent: Mapped[float | None] = mapped_column(Float)
    partial_unexpected_list: Mapped[list | None] = mapped_column(JSON)

    run = relationship("DataQualityRun", back_populates="results")

    __table_args__ = (
        Index("idx_dq_expectation_run", "run_id"),
        Index("idx_dq_expectation_type", "expectation_type"),
    )
