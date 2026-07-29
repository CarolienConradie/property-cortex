import uuid
from sqlalchemy import String, Float, Integer, ForeignKey, DateTime, Text, Index
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship
from geoalchemy2 import Geometry
from datetime import datetime

from app.infrastructure.db.base import Base


class Province(Base):
    __tablename__ = "provinces"

    code: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    geometry: Mapped[str] = mapped_column(Geometry("MULTIPOLYGON", srid=4326), nullable=True)
    area_sq_km: Mapped[float | None] = mapped_column(Float)
    population: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    municipalities = relationship("Municipality", back_populates="province")
    suburbs = relationship("Suburb", back_populates="province")


class Municipality(Base):
    __tablename__ = "municipalities"

    code: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    province_code: Mapped[str] = mapped_column(ForeignKey("provinces.code"))
    municipality_type: Mapped[str] = mapped_column(String(50))
    geometry: Mapped[str] = mapped_column(Geometry("MULTIPOLYGON", srid=4326), nullable=True)
    area_sq_km: Mapped[float | None] = mapped_column(Float)
    population: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    province = relationship("Province", back_populates="municipalities")
    suburbs = relationship("Suburb", back_populates="municipality")


class Suburb(Base):
    __tablename__ = "suburbs"

    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    municipality_code: Mapped[str] = mapped_column(ForeignKey("municipalities.code"))
    province_code: Mapped[str] = mapped_column(ForeignKey("provinces.code"))
    geometry: Mapped[str] = mapped_column(Geometry("MULTIPOLYGON", srid=4326), nullable=True)
    population: Mapped[int | None] = mapped_column(Integer)
    avg_income: Mapped[float | None] = mapped_column(Float)
    crime_index: Mapped[float | None] = mapped_column(Float)
    walk_score: Mapped[float | None] = mapped_column(Float)
    transit_score: Mapped[float | None] = mapped_column(Float)
    h3_8_indexes: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    province = relationship("Province", back_populates="suburbs")
    municipality = relationship("Municipality", back_populates="suburbs")

    __table_args__ = (
        Index("idx_suburbs_name", "name"),
        Index("idx_suburbs_geom", "geometry", postgresql_using="gist"),
    )


class Street(Base):
    __tablename__ = "streets"

    code: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    suburb_code: Mapped[str] = mapped_column(ForeignKey("suburbs.code"))
    geometry: Mapped[str] = mapped_column(Geometry("LINESTRING", srid=4326), nullable=True)
    h3_8_indexes: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    properties = relationship("Property", back_populates="street")

    __table_args__ = (
        Index("idx_streets_suburb_code", "suburb_code"),
        Index("idx_streets_geom", "geometry", postgresql_using="gist"),
    )
