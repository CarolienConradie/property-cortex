from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4


class PropertyType(StrEnum):
    HOUSE = "house"
    APARTMENT = "apartment"
    TOWNHOUSE = "townhouse"
    VACANT_LAND = "vacant_land"
    FARM = "farm"
    COMMERCIAL = "commercial"
    INDUSTRIAL = "industrial"


class ZoningType(StrEnum):
    RESIDENTIAL = "residential"
    COMMERCIAL = "commercial"
    INDUSTRIAL = "industrial"
    AGRICULTURAL = "agricultural"
    MIXED_USE = "mixed_use"


class ConditionType(StrEnum):
    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"
    RENOVATION = "renovation_required"


@dataclass
class GeoLocation:
    latitude: Decimal
    longitude: Decimal
    h3_8: str | None = None
    h3_9: str | None = None
    h3_10: str | None = None

    def to_dict(self) -> dict:
        return {
            "latitude": float(self.latitude),
            "longitude": float(self.longitude),
            "h3_8": self.h3_8,
            "h3_9": self.h3_9,
            "h3_10": self.h3_10,
        }


@dataclass
class Address:
    street: str | None = None
    suburb: str | None = None
    town: str | None = None
    city: str | None = None
    province: str | None = None
    country: str = "South Africa"
    postal_code: str | None = None

    def to_dict(self) -> dict:
        return {
            "street": self.street,
            "suburb": self.suburb,
            "town": self.town,
            "city": self.city,
            "province": self.province,
            "country": self.country,
            "postal_code": self.postal_code,
        }


@dataclass
class PropertyFeatures:
    bedrooms: int = 0
    bathrooms: int = 0
    parking: int = 0
    garage: int = 0
    has_pool: bool = False
    has_security: bool = False
    has_fibre: bool = False
    has_solar: bool = False
    has_inverter: bool = False
    has_borehole: bool = False
    is_estate: bool = False


@dataclass
class PropertyEntity:
    id: UUID = field(default_factory=uuid4)
    sg_code_21: str = ""
    address: Address = field(default_factory=Address)
    location: GeoLocation | None = None
    property_type: PropertyType = PropertyType.HOUSE
    zoning: ZoningType = ZoningType.RESIDENTIAL
    condition: ConditionType = ConditionType.GOOD
    erf_size_sq_m: Decimal | None = None
    floor_area_sq_m: Decimal | None = None
    features: PropertyFeatures = field(default_factory=PropertyFeatures)
    year_built: int | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def age(self, reference_year: int = 2026) -> int:
        if self.year_built:
            return reference_year - self.year_built
        return 0

    def density_ratio(self) -> float | None:
        if self.erf_size_sq_m and self.erf_size_sq_m > 0 and self.floor_area_sq_m:
            return float(self.floor_area_sq_m / self.erf_size_sq_m)
        return None

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "sg_code_21": self.sg_code_21,
            "address": self.address.to_dict(),
            "location": self.location.to_dict() if self.location else None,
            "property_type": self.property_type.value,
            "zoning": self.zoning.value,
            "condition": self.condition.value,
            "erf_size_sq_m": float(self.erf_size_sq_m) if self.erf_size_sq_m else None,
            "floor_area_sq_m": float(self.floor_area_sq_m) if self.floor_area_sq_m else None,
            "features": {
                "bedrooms": self.features.bedrooms,
                "bathrooms": self.features.bathrooms,
                "parking": self.features.parking,
                "garage": self.features.garage,
                "has_pool": self.features.has_pool,
                "has_security": self.features.has_security,
                "has_fibre": self.features.has_fibre,
                "has_solar": self.features.has_solar,
                "has_inverter": self.features.has_inverter,
                "has_borehole": self.features.has_borehole,
                "is_estate": self.features.is_estate,
            },
            "year_built": self.year_built,
            "age": self.age(),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


class PropertySaleEntity:
    def __init__(
        self,
        property_id: UUID,
        sale_date: date,
        sale_price: Decimal,
        deed_number: str | None = None,
        buyer_type: str | None = None,
        seller_type: str | None = None,
    ):
        self.id = uuid4()
        self.property_id = property_id
        self.sale_date = sale_date
        self.sale_price = sale_price
        self.deed_number = deed_number
        self.buyer_type = buyer_type
        self.seller_type = seller_type


@dataclass
class MarketStats:
    median_price: Decimal | None = None
    avg_price: Decimal | None = None
    price_per_sqm: Decimal | None = None
    sales_volume: int = 0
    days_on_market: int | None = None
    volatility: float | None = None


@dataclass
class InvestmentScore:
    score: int
    components: dict
    recommendation: str | None = None
    explanation: str | None = None

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "components": self.components,
            "recommendation": self.recommendation,
            "explanation": self.explanation,
        }
