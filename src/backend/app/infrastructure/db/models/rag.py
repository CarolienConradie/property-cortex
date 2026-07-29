import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, Float, Index, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import Mapped, mapped_column
import enum

from app.infrastructure.db.base import Base


class DocumentSource(str, enum.Enum):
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
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("idx_doc_embeddings_source", "source_type", "source_id"),
        Index("idx_doc_embeddings_type", "source_type"),
    )
