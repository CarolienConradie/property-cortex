import uuid
from datetime import UTC, datetime

from app.infrastructure.db.base import Base
from sqlalchemy import DateTime, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column


class SystemLog(Base):
    """Persistent application activity log surfaced on the Admin › System Logs tab.

    Written to by both an automatic WARNING+ logging handler (errors/warnings
    from anywhere in the app) and explicit ``log_event`` calls for business
    events (ETL runs, predictions, data-quality validations).
    """

    __tablename__ = "system_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), nullable=False
    )
    level: Mapped[str] = mapped_column(String(20), nullable=False)  # info|success|warning|error
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    __table_args__ = (Index("idx_system_logs_created_at", "created_at"),)
