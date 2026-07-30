import logging
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
import polars as pl
from app.core.config import settings
from app.infrastructure.db.models.property import Property, PropertyValuation
from app.infrastructure.pipelines.base import BasePipeline
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

FIELD_ALIASES: dict[str, dict[str, str]] = {
    "sg_code_21": {"cape_town": "SG21_26_CODE", "george": "SG_CODE", "default": "sg_code_21"},
    "market_value": {"cape_town": "MARKET_VALUE", "default": "market_value"},
    "erf_size": {"cape_town": "ERF_SIZE", "default": "erf_size"},
    "category": {"cape_town": "CATEGORY", "default": "category"},
    "owner": {"cape_town": "OWNER_NAME", "default": "owner"},
    "address": {"cape_town": "PHYSICAL_ADDRESS", "default": "address"},
}

MUNICIPALITIES = {
    "cape_town": {
        "name": "City of Cape Town",
        "province": "WC",
        "valuation_url": "https://citymaps.capetown.gov.za/agsext1/rest/services",
        "roll_name": "GV2025",
        "extractor": "arcgis_paged",
        "layer": "GV2025/MapServer/0",
    },
    "ekurhuleni": {
        "name": "Ekurhuleni Metropolitan Municipality",
        "province": "GP",
        "valuation_url": "https://publicportal.evaluations.co.za/emm/public/",
        "roll_name": "GV2025",
        "extractor": "generic",
    },
    "george": {
        "name": "George Local Municipality",
        "province": "WC",
        "valuation_url": "https://gis.george.gov.za/server/rest/services/CONSOLIDATED_VALUATION_ROLL/FeatureServer/0",
        "roll_name": "Consolidated",
        "extractor": "arcgis_simple",
    },
    "johannesburg": {
        "name": "City of Johannesburg",
        "province": "GP",
        "valuation_url": "https://maps.joburg.org.za/arcgis/rest/services/Valuation_Roll/FeatureServer",
        "roll_name": "GV2025",
        "extractor": "arcgis_paged",
        "layer": "0",
    },
    "tshwane": {
        "name": "City of Tshwane",
        "province": "GP",
        "valuation_url": "https://webmaps.tshwane.gov.za/arcgis/rest/services/Valuation/FeatureServer",
        "roll_name": "GV2025",
        "extractor": "arcgis_paged",
        "layer": "0",
    },
    "durban": {
        "name": "eThekwini Metropolitan Municipality",
        "province": "KZN",
        "valuation_url": "https://gis.durban.gov.za/arcgis/rest/services/Property/ValuationRoll/FeatureServer",
        "roll_name": "GV2025",
        "extractor": "arcgis_paged",
        "layer": "0",
    },
    "nelson_mandela_bay": {
        "name": "Nelson Mandela Bay Metropolitan Municipality",
        "province": "EC",
        "valuation_url": "https://gis.nelsonmandelabay.gov.za/arcgis/rest/services/Valuation_Roll/FeatureServer",
        "roll_name": "GV2025",
        "extractor": "arcgis_paged",
        "layer": "0",
    },
}


def _resolve_url(municipality: str) -> str | None:
    mapping = {
        "johannesburg": settings.joburg_valuation_url,
        "tshwane": settings.tshwane_valuation_url,
        "durban": settings.durban_valuation_url,
        "nelson_mandela_bay": settings.nmb_valuation_url,
        "cape_town": settings.capetown_valuation_url,
    }
    return mapping.get(municipality)


class ValuationRollPipeline(BasePipeline):
    quality_suites = ["valuation"]

    """
    ETL pipeline for municipal valuation rolls.

    Downloads valuation roll data from municipal GIS services and
    loads it into the properties and property_valuations tables.

    Supports multiple municipalities with different data formats.
    """

    def __init__(self, db: Session, municipality: str = "cape_town"):
        super().__init__(db)
        self.municipality = municipality
        base_url = _resolve_url(municipality)
        self.config = {**MUNICIPALITIES[municipality]}
        if base_url:
            self.config["valuation_url"] = base_url
        self.http_client = httpx.Client(timeout=120.0, verify=False)

    def extract(self) -> list[dict]:
        logger.info(f"Extracting valuation roll for {self.config['name']}...")
        extractor_type = self.config.get("extractor", "generic")
        if extractor_type == "arcgis_paged":
            return self._extract_arcgis_paged()
        elif extractor_type == "arcgis_simple":
            return self._extract_arcgis_simple()
        else:
            return self._extract_generic()

    def _build_query_url(self) -> str:
        base = self.config["valuation_url"].rstrip("/")
        layer = self.config.get("layer", "0")
        return f"{base}/{layer}/query"

    def _extract_arcgis_paged(self) -> list[dict]:
        base_query = self._build_query_url()
        params = "where=1%3D1&outFields=*&returnGeometry=true&f=geojson&resultRecordCount=2000"
        query_url = f"{base_query}?{params}"

        all_features = []
        offset = 0
        while True:
            url = f"{query_url}&resultOffset={offset}"
            try:
                resp = self.http_client.get(url)
                resp.raise_for_status()
                data = resp.json()
                features = data.get("features", [])
                if not features:
                    break
                all_features.extend(features)
                offset += len(features)
                logger.info(f"  Fetched {len(all_features)} records so far...")
            except Exception as e:
                logger.error(f"Failed at offset {offset}: {e}")
                break
        logger.info(f"Extracted {len(all_features)} properties from {self.config['name']}")
        return all_features

    def _extract_arcgis_simple(self) -> list[dict]:
        query_url = f"{self._build_query_url()}?where=1%3D1&outFields=*&f=json"
        try:
            resp = self.http_client.get(query_url)
            resp.raise_for_status()
            data = resp.json()
            return data.get("features", [])
        except Exception as e:
            logger.error(f"Failed to fetch {self.config['name']} data: {e}")
            return []

    def _extract_generic(self) -> list[dict]:
        logger.warning("Generic extractor not implemented for %s", self.config["name"])
        return []

    def _field(self, attrs: dict, field: str) -> Any:
        aliases = FIELD_ALIASES.get(field, {})
        for key in [aliases.get(self.municipality), aliases.get("default"), field]:
            if key and key in attrs:
                val = attrs[key]
                if val is not None and str(val) not in ("None", "", "null"):
                    return val
        return None

    def transform(self, raw: list[dict]) -> pl.DataFrame:
        logger.info("Transforming valuation roll data...")
        rows = []
        for feature in raw:
            attrs = feature.get("attributes", feature.get("properties", {}))
            geo = feature.get("geometry", {})

            lat = self._get_coord(geo, "y") or self._get_coord(geo, "latitude")
            lon = self._get_coord(geo, "x") or self._get_coord(geo, "longitude")

            sg_code = str(self._field(attrs, "sg_code_21") or "")
            if not sg_code or sg_code == "None":
                prop_ref = attrs.get("PROPERTY_REFERENCE", attrs.get("property_ref", ""))
                sg_code = f"{self.municipality[:2].upper()}-{prop_ref}"

            market_value = self._safe_decimal(self._field(attrs, "market_value"))
            erf_size = self._safe_decimal(self._field(attrs, "erf_size"))
            category = str(self._field(attrs, "category") or "")
            owner = str(self._field(attrs, "owner") or "")
            physical_address = str(self._field(attrs, "address") or "")

            rows.append(
                {
                    "sg_code_21": sg_code,
                    "property_type": self._infer_property_type(category),
                    "latitude": lat,
                    "longitude": lon,
                    "erf_size_sq_m": erf_size,
                    "market_value": market_value,
                    "category": category,
                    "owner": owner,
                    "address": physical_address,
                    "roll_name": self.config["roll_name"],
                    "municipality": self.config["name"],
                    "province_code": self.config["province"],
                }
            )

        return pl.DataFrame(rows)

    def _get_coord(self, geo: dict, key: str) -> Decimal | None:
        val = geo.get(key) if geo else None
        if val is not None:
            try:
                return Decimal(str(val))
            except (ValueError, TypeError):
                pass
        return None

    def _safe_decimal(self, val: Any) -> Decimal | None:
        if val is None:
            return None
        try:
            cleaned = str(val).replace(" ", "").replace(",", "")
            return Decimal(cleaned)
        except (ValueError, TypeError, InvalidOperation):
            return None

    def _infer_property_type(self, category: str) -> str:
        cat = category.upper()
        words = set(cat.split())
        if "RESIDENTIAL" in cat or "HOUSE" in words:
            return "house"
        if "SECTIONAL" in cat or "APARTMENT" in cat or "FLAT" in words:
            return "apartment"
        if "COMMERCIAL" in cat or "RETAIL" in words or "OFFICE" in words:
            return "commercial"
        if "INDUSTRIAL" in cat or "FACTORY" in words or "WAREHOUSE" in words:
            return "industrial"
        if "AGRICULTURAL" in cat or "FARM" in words:
            return "farm"
        if "VACANT" in words or "LAND" in words:
            return "vacant_land"
        return "other"

    def load(self, df: pl.DataFrame) -> int:
        if df.height == 0:
            logger.warning("No valuation data to load")
            return 0

        count = 0
        for row in df.iter_rows(named=True):
            if not row["latitude"] or not row["longitude"]:
                continue

            existing = (
                self.db.query(Property).filter(Property.sg_code_21 == row["sg_code_21"]).first()
            )

            if not existing:
                prop = Property(
                    sg_code_21=row["sg_code_21"],
                    property_type=row["property_type"],
                    latitude=row["latitude"],
                    longitude=row["longitude"],
                    location=f"SRID=4326;POINT({row['longitude']} {row['latitude']})",
                    erf_size_sq_m=row["erf_size_sq_m"],
                )
                self.db.add(prop)
                self.db.flush()

                if row["market_value"]:
                    val = PropertyValuation(
                        property_id=prop.id,
                        valuation_date=date.today(),
                        market_value=row["market_value"],
                        source=f"valuation_roll_{row['roll_name']}",
                        roll_year=self._extract_year(row["roll_name"]),
                        category=row["category"],
                    )
                    self.db.add(val)
                count += 1
            elif row["market_value"]:
                existing_val = (
                    self.db.query(PropertyValuation)
                    .filter(
                        PropertyValuation.property_id == existing.id,
                        PropertyValuation.source == f"valuation_roll_{row['roll_name']}",
                    )
                    .first()
                )
                if not existing_val:
                    val = PropertyValuation(
                        property_id=existing.id,
                        valuation_date=date.today(),
                        market_value=row["market_value"],
                        source=f"valuation_roll_{row['roll_name']}",
                        roll_year=self._extract_year(row["roll_name"]),
                        category=row["category"],
                    )
                    self.db.add(val)
                    count += 1

        self.db.commit()
        logger.info(f"Loaded {count} properties from valuation roll")
        return count

    def _extract_year(self, roll_name: str) -> int:
        import re

        match = re.search(r"(\d{4})", roll_name)
        return int(match.group(1)) if match else date.today().year
