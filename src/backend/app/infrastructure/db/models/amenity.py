import uuid
from datetime import UTC, datetime
from decimal import Decimal

from app.infrastructure.db.base import Base
from geoalchemy2 import Geometry
from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column


class Amenity(Base):
    __tablename__ = "amenities"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    osm_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    amenity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str | None] = mapped_column(String(255))
    latitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    location: Mapped[str] = mapped_column(Geometry("POINT", srid=4326, spatial_index=False))
    suburb_code: Mapped[str | None] = mapped_column(ForeignKey("suburbs.code"))
    h3_8: Mapped[str | None] = mapped_column(String(20))
    category: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    __table_args__ = (
        Index("idx_amenities_type", "amenity_type"),
        Index("idx_amenities_location", "location", postgresql_using="gist"),
        Index("idx_amenities_h3_8", "h3_8"),
        Index("idx_amenities_osm_id", "osm_id", unique=True),
    )


class Road(Base):
    __tablename__ = "roads"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    osm_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    name: Mapped[str | None] = mapped_column(String(255))
    road_type: Mapped[str] = mapped_column(String(50), nullable=False)
    geometry: Mapped[str] = mapped_column(Geometry("LINESTRING", srid=4326, spatial_index=False))
    surface: Mapped[str | None] = mapped_column(String(50))
    speed_limit: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    __table_args__ = (
        Index("idx_roads_type", "road_type"),
        Index("idx_roads_geometry", "geometry", postgresql_using="gist"),
        Index("idx_roads_osm_id", "osm_id", unique=True),
    )


class PublicTransportStop(Base):
    __tablename__ = "public_transport_stops"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    osm_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    name: Mapped[str | None] = mapped_column(String(255))
    stop_type: Mapped[str] = mapped_column(String(50), nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    location: Mapped[str] = mapped_column(Geometry("POINT", srid=4326, spatial_index=False))
    suburb_code: Mapped[str | None] = mapped_column(ForeignKey("suburbs.code"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    __table_args__ = (
        Index("idx_transport_stop_type", "stop_type"),
        Index("idx_transport_stop_location", "location", postgresql_using="gist"),
        Index("idx_transport_osm_id", "osm_id", unique=True),
    )
