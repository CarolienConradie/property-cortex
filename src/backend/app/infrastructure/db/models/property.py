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
    # The source's unique identifier for the property. Named for the South
    # African Surveyor General code it originally held; other countries key
    # differently (a UK Land Registry transaction is a GUID), so it is sized for
    # any source-scoped id rather than for SG codes alone.
    sg_code_21: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    # ISO-3166 alpha-2. The platform is multi-country: South African properties
    # are keyed by SG code, UK ones by a Land Registry transaction id, and every
    # market-scoped query filters on this column.
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="ZA")
    street_code: Mapped[str | None] = mapped_column(ForeignKey("streets.code"))
    suburb_code: Mapped[str | None] = mapped_column(ForeignKey("suburbs.code"), index=True)
    property_type: Mapped[str] = mapped_column(String(50), nullable=False)
    erf_number: Mapped[str | None] = mapped_column(String(50))
    portion: Mapped[str | None] = mapped_column(String(10))
    latitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal] = mapped_column(Numeric(10, 7))
    location: Mapped[str] = mapped_column(Geometry("POINT", srid=4326, spatial_index=False))
    location_accuracy: Mapped[str | None] = mapped_column(String(20))
    # UK properties join to EPC certificates on postcode + house number, and it
    # is the natural search key for users. South African rows leave it null.
    postcode: Mapped[str | None] = mapped_column(String(12))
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
    suburb = relationship("Suburb", back_populates="properties")
    sales = relationship("PropertySale", back_populates="property")
    valuations = relationship("PropertyValuation", back_populates="property")
    predictions = relationship("MLPrediction", back_populates="property")
    rental_listings = relationship("RentalListing", back_populates="property")
    for_sale_listings = relationship("ForSaleListing", back_populates="property")

    __table_args__ = (
        Index("idx_properties_sg_code", "sg_code_21", unique=True),
        Index("idx_properties_location", "location", postgresql_using="gist"),
        Index("idx_properties_h3_8", "h3_8"),
        Index("idx_properties_country", "country_code"),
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


class ForSaleListing(Base):
    __tablename__ = "for_sale_listings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    property_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("properties.id"))
    listing_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    title: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(String(500))
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    bedrooms: Mapped[int | None] = mapped_column(Integer)
    bathrooms: Mapped[int | None] = mapped_column(Integer)
    parking: Mapped[int | None] = mapped_column(Integer)
    floor_area_sq_m: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    erf_size_sq_m: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    address: Mapped[str | None] = mapped_column(String(500))
    suburb: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(100))
    province: Mapped[str | None] = mapped_column(String(100))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    listing_url: Mapped[str | None] = mapped_column(String(1000))
    image_url: Mapped[str | None] = mapped_column(String(1000))
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    listing_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC)
    )

    property = relationship("Property", back_populates="for_sale_listings")

    __table_args__ = (
        Index("idx_fsl_property_id", "property_id"),
        Index("idx_fsl_listing_id", "listing_id", unique=True),
        Index("idx_fsl_suburb", "suburb"),
        Index("idx_fsl_price", "price"),
        Index("idx_fsl_date", "listing_date"),
    )
