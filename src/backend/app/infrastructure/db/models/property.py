import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from app.infrastructure.db.base import Base
from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class Property(Base):
    __tablename__ = "properties"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sg_code_21: Mapped[str] = mapped_column(String(21), unique=True, nullable=False)
    street_code: Mapped[str | None] = mapped_column(ForeignKey("streets.code"))
    property_type: Mapped[str] = mapped_column(String(50), nullable=False)
    erf_number: Mapped[str | None] = mapped_column(String(50))
    portion: Mapped[str | None] = mapped_column(String(10))
    latitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    location: Mapped[str] = mapped_column(Geometry("POINT", srid=4326, spatial_index=False))
    h3_8: Mapped[str | None] = mapped_column(String(20))
    h3_9: Mapped[str | None] = mapped_column(String(20))
    h3_10: Mapped[str | None] = mapped_column(String(20))
    erf_size_sq_m: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    floor_area_sq_m: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    bedrooms: Mapped[int | None] = mapped_column(Integer)
    bathrooms: Mapped[int | None] = mapped_column(Integer)
    parking: Mapped[int | None] = mapped_column(Integer)
    garage: Mapped[int | None] = mapped_column(Integer)
    has_pool: Mapped[bool | None] = mapped_column(Boolean)
    has_security: Mapped[bool | None] = mapped_column(Boolean)
    has_fibre: Mapped[bool | None] = mapped_column(Boolean)
    has_solar: Mapped[bool | None] = mapped_column(Boolean)
    has_inverter: Mapped[bool | None] = mapped_column(Boolean)
    has_borehole: Mapped[bool | None] = mapped_column(Boolean)
    is_estate: Mapped[bool | None] = mapped_column(Boolean)
    zoning: Mapped[str | None] = mapped_column(String(50))
    year_built: Mapped[int | None] = mapped_column(Integer)
    condition: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC)
    )

    street = relationship("Street", back_populates="properties")
    sales = relationship("PropertySale", back_populates="property")
    valuations = relationship("PropertyValuation", back_populates="property")
    predictions = relationship("MLPrediction", back_populates="property")
    rental_listings = relationship("RentalListing", back_populates="property")

    __table_args__ = (
        Index("idx_properties_sg_code", "sg_code_21", unique=True),
        Index("idx_properties_location", "location", postgresql_using="gist"),
        Index("idx_properties_h3_8", "h3_8"),
        Index("idx_properties_type", "property_type"),
        Index("idx_properties_bedrooms", "bedrooms"),
    )


class PropertySale(Base):
    __tablename__ = "property_sales"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    property_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("properties.id"))
    sale_date: Mapped[date] = mapped_column(Date, nullable=False)
    sale_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    deed_number: Mapped[str | None] = mapped_column(String(50))
    buyer_type: Mapped[str | None] = mapped_column(String(50))
    seller_type: Mapped[str | None] = mapped_column(String(50))
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    property = relationship("Property", back_populates="sales")

    __table_args__ = (
        Index("idx_sales_property_id", "property_id"),
        Index("idx_sales_date", "sale_date"),
        Index("idx_sales_price", "sale_price"),
    )


class PropertyValuation(Base):
    __tablename__ = "property_valuations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    property_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("properties.id"))
    valuation_date: Mapped[date] = mapped_column(Date, nullable=False)
    market_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    roll_year: Mapped[int | None] = mapped_column(Integer)
    category: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    property = relationship("Property", back_populates="valuations")

    __table_args__ = (
        Index("idx_valuations_property_id", "property_id"),
        Index("idx_valuations_date", "valuation_date"),
    )


class RentalListing(Base):
    __tablename__ = "rental_listings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    property_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("properties.id"))
    monthly_rent: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    listing_date: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))

    property = relationship("Property", back_populates="rental_listings")

    __table_args__ = (
        Index("idx_rental_property_id", "property_id"),
        Index("idx_rental_date", "listing_date"),
    )
