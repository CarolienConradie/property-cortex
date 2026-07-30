import enum
import uuid
from datetime import UTC, datetime

from app.infrastructure.db.base import Base
from sqlalchemy import DateTime, Float, Index, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column


class DocumentSource(enum.StrEnum):
    PROPERTY = "property"
    SUBURB = "suburb"
    AMENITY = "amenity"
    MARKET = "market"
    CRIME = "crime"
    CENSUS = "census"
    EXPLANATION = "explanation"


class DocumentEmbedding(Base):
    __tablename__ = "document_embeddings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_id: Mapped[str] = mapped_column(String(100), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(ARRAY(Float), nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    __table_args__ = (
        Index("idx_doc_embeddings_source", "source_type", "source_id"),
        Index("idx_doc_embeddings_type", "source_type"),
    )
