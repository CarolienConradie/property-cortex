import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from app.infrastructure.db.base import Base
from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class CrimeRecord(Base):
    __tablename__ = "crime_records"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    police_station: Mapped[str] = mapped_column(String(200), nullable=False)
    police_station_code: Mapped[str | None] = mapped_column(String(20))
    crime_category: Mapped[str] = mapped_column(String(100), nullable=False)
    incident_count: Mapped[int] = mapped_column(Integer, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    quarter: Mapped[int | None] = mapped_column(Integer)
    month: Mapped[int | None] = mapped_column(Integer)
    suburb_code: Mapped[str | None] = mapped_column(ForeignKey("suburbs.code"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    __table_args__ = (
        Index("idx_crime_station", "police_station"),
        Index("idx_crime_category", "crime_category"),
        Index("idx_crime_year", "year"),
        Index("idx_crime_suburb", "suburb_code"),
    )


class EconomicIndicator(Base):
    __tablename__ = "economic_indicators"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    indicator_code: Mapped[str] = mapped_column(String(50), nullable=False)
    indicator_name: Mapped[str] = mapped_column(String(200), nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    frequency: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    __table_args__ = (
        Index("idx_economic_code", "indicator_code"),
        Index("idx_economic_date", "date"),
    )


class MLPrediction(Base):
    __tablename__ = "ml_predictions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    property_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("properties.id"))
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    prediction_type: Mapped[str] = mapped_column(String(50), nullable=False)
    prediction_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    lower_bound: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    upper_bound: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    confidence_level: Mapped[float | None] = mapped_column(Float)
    features_json: Mapped[dict | None] = mapped_column(JSON)
    shap_values: Mapped[dict | None] = mapped_column(JSON)
    shap_base_value: Mapped[float | None] = mapped_column(Float)
    feature_importance: Mapped[dict | None] = mapped_column(JSON)
    prediction_date: Mapped[date] = mapped_column(Date, nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    property = relationship("Property", back_populates="predictions")

    __table_args__ = (
        Index("idx_ml_property_id", "property_id"),
        Index("idx_ml_model_name", "model_name"),
        Index("idx_ml_prediction_type", "prediction_type"),
        Index("idx_ml_prediction_date", "prediction_date"),
    )


class NeighbourhoodCluster(Base):
    __tablename__ = "neighbourhood_clusters"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    cluster_id: Mapped[int] = mapped_column(Integer, nullable=False)
    cluster_name: Mapped[str] = mapped_column(String(100), nullable=False)
    cluster_description: Mapped[str | None] = mapped_column(Text)
    centroid_lat: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    centroid_lon: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    suburbs: Mapped[list] = mapped_column(JSON)
    characteristics: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))


class CensusData(Base):
    __tablename__ = "census_data"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ward_code: Mapped[str] = mapped_column(String(10), nullable=False)
    suburb_code: Mapped[str | None] = mapped_column(ForeignKey("suburbs.code"))
    municipality_code: Mapped[str | None] = mapped_column(String(10))
    province_code: Mapped[str | None] = mapped_column(String(2))
    total_population: Mapped[int | None] = mapped_column(Integer)
    household_count: Mapped[int | None] = mapped_column(Integer)
    population_density: Mapped[float | None] = mapped_column(Float)
    median_age: Mapped[float | None] = mapped_column(Float)
    female_pct: Mapped[float | None] = mapped_column(Float)
    male_pct: Mapped[float | None] = mapped_column(Float)
    employed_pct: Mapped[float | None] = mapped_column(Float)
    unemployed_pct: Mapped[float | None] = mapped_column(Float)
    no_schooling_pct: Mapped[float | None] = mapped_column(Float)
    matric_pct: Mapped[float | None] = mapped_column(Float)
    higher_edu_pct: Mapped[float | None] = mapped_column(Float)
    formal_dwelling_pct: Mapped[float | None] = mapped_column(Float)
    informal_dwelling_pct: Mapped[float | None] = mapped_column(Float)
    piped_water_pct: Mapped[float | None] = mapped_column(Float)
    flush_toilet_pct: Mapped[float | None] = mapped_column(Float)
    electricity_pct: Mapped[float | None] = mapped_column(Float)
    avg_household_income: Mapped[float | None] = mapped_column(Float)
    median_household_income: Mapped[float | None] = mapped_column(Float)
    census_year: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    __table_args__ = (
        Index("idx_census_ward", "ward_code"),
        Index("idx_census_suburb", "suburb_code"),
        Index("idx_census_year", "census_year"),
        Index("idx_census_ward_year", "ward_code", "census_year", unique=True),
    )


class InvestmentScore(Base):
    __tablename__ = "investment_scores"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    property_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("properties.id"))
    suburb_code: Mapped[str] = mapped_column(ForeignKey("suburbs.code"))
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    score_components: Mapped[dict] = mapped_column(JSON)
    recommendation: Mapped[str | None] = mapped_column(String(50))
    explanation: Mapped[str | None] = mapped_column(Text)
    calculated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    __table_args__ = (
        Index("idx_investment_property_id", "property_id"),
        Index("idx_investment_suburb", "suburb_code"),
    )
