import uuid
from datetime import UTC, datetime

from app.infrastructure.db.base import Base
from geoalchemy2 import Geometry
from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class Province(Base):
    __tablename__ = "provinces"

    code: Mapped[str] = mapped_column(String(5), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    geometry: Mapped[str] = mapped_column(
        Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=True
    )
    area_sq_km: Mapped[float | None] = mapped_column(Float)
    population: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    municipalities = relationship("Municipality", back_populates="province")
    suburbs = relationship("Suburb", back_populates="province")


class Municipality(Base):
    __tablename__ = "municipalities"

    code: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    province_code: Mapped[str] = mapped_column(ForeignKey("provinces.code"))
    municipality_type: Mapped[str] = mapped_column(String(50))
    geometry: Mapped[str] = mapped_column(
        Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=True
    )
    area_sq_km: Mapped[float | None] = mapped_column(Float)
    population: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    province = relationship("Province", back_populates="municipalities")
    suburbs = relationship("Suburb", back_populates="municipality")


class Suburb(Base):
    __tablename__ = "suburbs"

    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    municipality_code: Mapped[str] = mapped_column(ForeignKey("municipalities.code"))
    province_code: Mapped[str] = mapped_column(ForeignKey("provinces.code"))
    geometry: Mapped[str] = mapped_column(
        Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), nullable=True
    )
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    population: Mapped[int | None] = mapped_column(Integer)
    avg_income: Mapped[float | None] = mapped_column(Float)
    crime_index: Mapped[float | None] = mapped_column(Float)
    walk_score: Mapped[float | None] = mapped_column(Float)
    transit_score: Mapped[float | None] = mapped_column(Float)
    h3_8_indexes: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC)
    )

    province = relationship("Province", back_populates="suburbs")
    municipality = relationship("Municipality", back_populates="suburbs")
    properties = relationship("Property", back_populates="suburb")

    __table_args__ = (
        Index("idx_suburbs_name", "name"),
        Index("idx_suburbs_geom", "geometry", postgresql_using="gist"),
    )


class PoliceStationSuburb(Base):
    __tablename__ = "police_station_suburbs"

    police_station: Mapped[str] = mapped_column(String(200), primary_key=True)
    suburb_code: Mapped[str] = mapped_column(ForeignKey("suburbs.code"), nullable=False)


class WeatherRecord(Base):
    __tablename__ = "weather_records"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    suburb_code: Mapped[str] = mapped_column(ForeignKey("suburbs.code"), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    temp_max_c: Mapped[float | None] = mapped_column(Float)
    temp_min_c: Mapped[float | None] = mapped_column(Float)
    temp_mean_c: Mapped[float | None] = mapped_column(Float)
    wind_speed_max_kmh: Mapped[float | None] = mapped_column(Float)
    wind_gust_max_kmh: Mapped[float | None] = mapped_column(Float)
    wind_direction_deg: Mapped[float | None] = mapped_column(Float)
    precipitation_mm: Mapped[float | None] = mapped_column(Float)
    weather_code: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    __table_args__ = (
        UniqueConstraint("suburb_code", "recorded_at", "source", name="uq_weather_suburb_date"),
        Index("idx_weather_suburb", "suburb_code"),
        Index("idx_weather_recorded_at", "recorded_at"),
    )


class SuburbWindScore(Base):
    __tablename__ = "suburb_wind_scores"

    suburb_code: Mapped[str] = mapped_column(ForeignKey("suburbs.code"), primary_key=True)
    mean_wind_speed_100m: Mapped[float | None] = mapped_column(Float)
    windiness_score: Mapped[int | None] = mapped_column(Integer)
    dominant_direction_deg: Mapped[float | None] = mapped_column(Float)
    peak_wind_month: Mapped[str | None] = mapped_column(String(10))
    windy_months: Mapped[str | None] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC)
    )


class FloodZone(Base):
    __tablename__ = "flood_zones"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    feature_type: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(200))
    catchment: Mapped[str | None] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    geometry: Mapped[str] = mapped_column(Geometry(srid=4326, spatial_index=False), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    __table_args__ = (Index("idx_flood_zones_geom", "geometry", postgresql_using="gist"),)


class FireRiskZone(Base):
    __tablename__ = "fire_risk_zones"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str | None] = mapped_column(String(200))
    veg_type: Mapped[str] = mapped_column(String(40), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(20), nullable=False)  # high | medium | low
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    geometry: Mapped[str] = mapped_column(Geometry(srid=4326, spatial_index=False), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    __table_args__ = (Index("idx_fire_risk_zones_geom", "geometry", postgresql_using="gist"),)


class Street(Base):
    __tablename__ = "streets"

    code: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    suburb_code: Mapped[str] = mapped_column(ForeignKey("suburbs.code"))
    geometry: Mapped[str] = mapped_column(
        Geometry("LINESTRING", srid=4326, spatial_index=False), nullable=True
    )
    h3_8_indexes: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    properties = relationship("Property", back_populates="street")

    __table_args__ = (
        Index("idx_streets_suburb_code", "suburb_code"),
        Index("idx_streets_geom", "geometry", postgresql_using="gist"),
    )
