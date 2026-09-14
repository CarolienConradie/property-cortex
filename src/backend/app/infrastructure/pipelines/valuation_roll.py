import logging
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import h3
import httpx
import polars as pl
from app.infrastructure.db.models.property import Property, PropertyValuation
from app.infrastructure.pipelines.base import BasePipeline
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# Municipal valuation rolls published as open ArcGIS services.
#
# Sources that do NOT work, verified 2026-08-17 (kept so nobody re-investigates):
#   - City of Cape Town: no public market-value layer. web1.capetown.gov.za/web1/gv2025
#     is an ASP.NET WebForms page, and citymaps.capetown.gov.za exposes land parcels
#     (zoning/area) with no value field. A paid data licence is the only route.
#   - George: the CONSOLIDATED_VALUATION_ROLL service is gone — the server returns
#     "Service ... not started" and no valuation layer remains in its catalogue. The
#     surviving Property_Printing_Labels/1 layer is cadastre only (SG code, erf, area).
#
# The four sources below were found by searching the ArcGIS Online catalogue and were
# confirmed to carry real market values with usable geometry. Re-run that search
# periodically — more municipalities publish over time, and each new one is a
# MUNICIPALITIES entry rather than new code.

# Fields that must never be requested. These services expose owner names and, on some
# layers, account arrears, indigent status and metered consumption. None of that is
# needed to model a valuation, and it does not belong in a public repository. The
# allowlist in each municipality's `fields` map is the primary control; this denylist
# is the assertion that backs it up, so a careless edit fails loudly instead of quietly
# pulling personal data.
DENIED_FIELD_TOKENS = (
    "owner",
    "indigent",
    "balance",
    "consumption",
    "valuer",
    "account",
    "full_names",
)

MUNICIPALITIES: dict[str, dict[str, Any]] = {
    "oudtshoorn": {
        "name": "Oudtshoorn Municipality",
        "province": "WC",
        "roll_name": "Valuation Roll",
        "roll_year": 2023,
        "service": (
            "https://services5.arcgis.com/G8Pqo3DzH8fIDN8F/arcgis/rest/services"
            "/Oudtshoorn_Valuation_Spatial/FeatureServer"
        ),
        "value_layer": "0",
        # Values and geometry live on the same layer, so no join is needed.
        "geometry_layer": None,
        "where": "Market_Value>0",
        "fields": {
            "sg_code_21": "SG_CODE",
            "market_value": "Market_Value",
            "erf_size": "Extent__M2_",
            "category": "Category_of_Property",
            "address": "Physical_Address_of_the_Property",
            "suburb_name": "Township_Name",
            "erf_number": "ERF_No",
            "valuation_date": "DATE_STAMP",
        },
    },
    "hessequa": {
        "name": "Hessequa Municipality",
        "province": "WC",
        "roll_name": "Valuation Roll",
        "roll_year": 2022,
        "service": (
            "https://services2.arcgis.com/jKsK39SSOMoVrJ6W/arcgis/rest/services"
            "/HLM_Property_Valuation/FeatureServer"
        ),
        "value_layer": "0",
        # Values and geometry share a layer. The org also publishes a non-spatial
        # Valuation_Roll table with the same values plus owner and account
        # columns; this spatial layer is preferred precisely because it is the
        # narrower one.
        "geometry_layer": None,
        "where": "MarketValue>0",
        "fields": {
            "sg_code_21": "SG_Code",
            "market_value": "MarketValue",
            "erf_size": "Size",
            "category": "Prop_Category",
            "address": "Physical_Addr",
            "suburb_name": "Township",
            "erf_number": "Stand_No",
            "valuation_date": "DATE_STAMP",
        },
    },
    "mosselbay": {
        "name": "Mossel Bay Municipality",
        "province": "WC",
        "roll_name": "GV2022",
        "roll_year": 2022,
        "service": (
            "https://services2.arcgis.com/zuY4Mhfks1BWx36t/arcgis/rest/services"
            "/MB-Valuations/FeatureServer"
        ),
        "value_layer": "0",
        # Values and geometry share a layer, and this service publishes no owner
        # column at all — the only one of the four that does not.
        "geometry_layer": None,
        "where": "Market_Value>0",
        "fields": {
            "sg_code_21": "SG21CDE",
            "market_value": "Market_Value",
            "erf_size": "Effective_Extents",
            "category": "Category",
            "use_category": "Land_Use_Name",
            "address": "Full_Street_Address",
            "suburb_name": "Township_Name",
            "erf_number": "ERFNO",
            "valuation_date": "Valuation_Effect_Date",
            # '0' for ordinary erven; a unit number for sectional-title schemes.
            "scheme_unit_no": "Unit",
        },
    },
    "theewaterskloof": {
        "name": "Theewaterskloof Municipality",
        "province": "WC",
        "roll_name": "GV2018",
        "roll_year": 2018,
        "service": (
            "https://services9.arcgis.com/AarM6gZFl53xSKrw/arcgis/rest/services"
            "/TWK_Public_Viewer/FeatureServer"
        ),
        # Layer 7 is a non-spatial table holding the roll; layer 30 carries the
        # cadastral geometry. They join on the 21-digit SG code (89.3% exact match,
        # rising to 95.5% when sectional-title units fall back to their parent parcel).
        "value_layer": "7",
        "geometry_layer": "30",
        "geometry_key": "sg21_code",
        "where": "market_value>0",
        "fields": {
            "sg_code_21": "sgnumberonly21digits",
            "market_value": "market_value",
            "erf_size": "deeds_extent",
            "category": "rates_category",
            "use_category": "use_category",
            "suburb_name": "surburb",  # the service spells it this way
            "erf_number": "erf_number",
            "valuation_date": "effective_date",
            # Sectional-title units share their scheme's 21-digit code in this feed,
            # so the unit number is what separates one flat from another.
            "scheme_unit_no": "scheme_unit_no",
        },
    },
}

# ArcGIS caps a single response; every source here exceeds it, so paging is mandatory.
PAGE_SIZE = 2000

# Columns `transform` hands to `load`, in order.
OUTPUT_COLUMNS = (
    "sg_code_21",
    "property_type",
    "latitude",
    "longitude",
    "location_accuracy",
    "erf_size_sq_m",
    "market_value",
    "category",
    "erf_number",
    "valuation_date",
    "h3_8",
    "h3_9",
    "h3_10",
)

# H3 resolutions carried on every property. Resolution 8 (~0.7 km²) is the
# neighbourhood unit used for aggregate features; coarser cells derived from it
# provide the blocks that spatial cross-validation holds out.
H3_RESOLUTIONS = (8, 9, 10)

# Hessequa codes its categories as a three-letter use prefix plus a three-letter
# state suffix (RESIMP = residential improved, RESVAC = residential vacant,
# FARAGR = agricultural farm). Word matching alone cannot read these.
CATEGORY_CODE_PREFIXES = {
    "RES": "house",
    "FAR": "farm",
    "BUS": "commercial",
    "IND": "industrial",
    "MUN": "other",
    "PSP": "other",
    "PSI": "other",
    "PUB": "other",
}

# Oudtshoorn's and Hessequa's extent columns mix units — agricultural parcels
# appear at both 221 m² and 50,386,836 m². Anything outside this range is treated
# as unusable rather than silently fed to the model.
MIN_ERF_SIZE_SQ_M = Decimal("1")
MAX_ERF_SIZE_SQ_M = Decimal("99999999")


def _assert_fields_permitted(field_names: list[str]) -> None:
    """Fail loudly if an allowlist ever grows to include personal data."""
    for name in field_names:
        lowered = name.lower()
        for token in DENIED_FIELD_TOKENS:
            if token in lowered:
                raise ValueError(
                    f"Refusing to request field '{name}': matches denied token '{token}'. "
                    "Valuation modelling does not need owner or account data."
                )


class ValuationRollPipeline(BasePipeline):
    quality_suites = ["valuation"]

    """
    ETL pipeline for South African municipal valuation rolls.

    Pulls real market values from open ArcGIS services and loads them into the
    properties and property_valuations tables. Only allowlisted, non-personal
    fields are requested, so owner and account data never leaves the source.
    """

    def __init__(self, db: Session, municipality: str = "oudtshoorn"):
        super().__init__(db)
        if municipality not in MUNICIPALITIES:
            raise KeyError(
                f"Unknown municipality '{municipality}'. Available: {sorted(MUNICIPALITIES)}"
            )
        self.municipality = municipality
        self.config = MUNICIPALITIES[municipality]
        self.stats: dict[str, int] = {}
        self.http_client = httpx.Client(timeout=120.0)

    @property
    def source_tag(self) -> str:
        """Provenance written to PropertyValuation.source, used to gate training."""
        return f"valuation_roll_{self.municipality}"

    # ------------------------------------------------------------------ extract

    def _layer_url(self, layer: str) -> str:
        return f"{self.config['service'].rstrip('/')}/{layer}"

    def _fetch_paged(
        self,
        layer: str,
        out_fields: list[str],
        where: str,
        order_by: str,
        want_centroid: bool,
        want_geometry: bool = False,
    ) -> list[dict]:
        # Every request goes through here, geometry included, so the owner-data
        # denylist cannot be bypassed by a second HTTP path.
        _assert_fields_permitted(out_fields)
        url = self._layer_url(layer) + "/query"
        results: list[dict] = []
        offset = 0

        while True:
            params = {
                "where": where,
                "outFields": ",".join(out_fields),
                "returnGeometry": "false",
                "orderByFields": order_by,
                "resultOffset": offset,
                "resultRecordCount": PAGE_SIZE,
                "f": "json",
            }
            if want_centroid:
                # These are polygon layers; the centroid is the point we want and
                # asking the server for it avoids downloading full parcel rings.
                params["returnCentroid"] = "true"
                params["outSR"] = "4326"
            if want_geometry:
                # Full parcel outlines, for matching building footprints to the
                # parcel they stand on. 7 decimal places is ~1 cm.
                params["returnGeometry"] = "true"
                params["outSR"] = "4326"
                params["geometryPrecision"] = "7"

            resp = self.http_client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()

            if "error" in data:
                raise RuntimeError(f"ArcGIS error on layer {layer}: {data['error']}")

            features = data.get("features", [])
            if not features:
                break

            results.extend(features)
            offset += len(features)
            logger.info("  %s layer %s: %d records", self.municipality, layer, len(results))

            if len(features) < PAGE_SIZE and not data.get("exceededTransferLimit"):
                break

        return results

    def extract(self) -> dict[str, Any]:
        logger.info("Extracting valuation roll for %s...", self.config["name"])
        fields = self.config["fields"]
        value_fields = sorted(set(fields.values()))
        has_own_geometry = self.config.get("geometry_layer") is None

        rows = self._fetch_paged(
            layer=self.config["value_layer"],
            out_fields=value_fields,
            where=self.config["where"],
            order_by=fields["sg_code_21"],
            want_centroid=has_own_geometry,
        )

        centroids: dict[str, tuple[float, float]] = {}
        if not has_own_geometry:
            key = self.config["geometry_key"]
            geo_rows = self._fetch_paged(
                layer=self.config["geometry_layer"],
                out_fields=[key],
                where="1=1",
                order_by=key,
                want_centroid=True,
            )
            for feature in geo_rows:
                code = feature.get("attributes", {}).get(key)
                centroid = feature.get("centroid")
                if code and centroid and centroid.get("x") is not None:
                    centroids[str(code).strip()] = (centroid["x"], centroid["y"])
            logger.info("  geocoding table: %d parcel centroids", len(centroids))

        return {"rows": rows, "centroids": centroids}

    # ---------------------------------------------------------------- transform

    @staticmethod
    def _parent_parcel(sg_code: str) -> str | None:
        """Sectional-title units share their parent parcel's footprint."""
        if len(sg_code) == 21:
            return sg_code[:16] + "00000"
        return None

    @staticmethod
    def _unit_code(base_code: str, unit_no: Any) -> str | None:
        """
        Rebuild a distinct 21-digit SG code for a sectional-title unit.

        Theewaterskloof publishes every unit in a scheme under the scheme's own
        code with the last five digits zeroed, which collides on the unique
        sg_code_21 constraint. The last five digits are exactly where the unit
        number belongs, so writing it back reconstructs a well-formed code.
        """
        if unit_no is None or len(base_code) != 21 or not base_code.endswith("00000"):
            return None
        try:
            unit = int(unit_no)
        except (TypeError, ValueError):
            return None
        if not 0 < unit <= 99999:
            return None
        return base_code[:16] + f"{unit:05d}"

    @staticmethod
    def _add_h3_indices(df: pl.DataFrame) -> pl.DataFrame:
        """Attach H3 cell ids, which drive neighbourhood features and spatial CV blocks."""
        return df.with_columns(
            [
                pl.struct(["latitude", "longitude"])
                .map_elements(
                    lambda s, res=res: h3.latlng_to_cell(
                        float(s["latitude"]), float(s["longitude"]), res
                    ),
                    return_dtype=pl.Utf8,
                )
                .alias(f"h3_{res}")
                for res in H3_RESOLUTIONS
            ]
        )

    def _deduplicate(self, df: pl.DataFrame) -> pl.DataFrame:
        """
        Resolve the two distinct duplicate-key causes in these feeds.

        1. Sectional title: a scheme appears once as a parent row (no unit number)
           and once per unit. The parent covers the same building as its units, so
           keeping both would count the structure twice. Municipal rolls rate the
           units, so the parent is dropped wherever units exist.
        2. Multi-polygon parcels: one legal property whose footprint is several
           separate polygons returns one identical row per polygon. These collapse
           to a single property positioned at the mean of its parts.
        """
        if df.height == 0:
            return df

        before = df.height
        units_per_scheme = (
            df.filter(pl.col("is_unit")).select("scheme_base").unique().to_series().to_list()
        )
        if units_per_scheme:
            df = df.filter(pl.col("is_unit") | ~pl.col("scheme_base").is_in(units_per_scheme))
            self.stats["scheme_parents_dropped"] = before - df.height

        before = df.height
        df = (
            df.group_by("sg_code_21")
            .agg(
                pl.col("latitude").mean().alias("latitude"),
                pl.col("longitude").mean().alias("longitude"),
                pl.len().alias("polygon_parts"),
                pl.all().exclude("latitude", "longitude", "sg_code_21").first(),
            )
            .drop("polygon_parts")
        )
        self.stats["multipolygon_rows_merged"] = before - df.height
        return df

    def transform(self, raw: dict[str, Any]) -> pl.DataFrame:
        logger.info("Transforming valuation roll data...")
        fields = self.config["fields"]
        centroids = raw["centroids"]
        has_own_geometry = self.config.get("geometry_layer") is None

        stats = dict.fromkeys(
            ("no_sg_code", "no_geometry", "no_value", "bad_erf_size", "geocoded_parent"), 0
        )
        rows: list[dict[str, Any]] = []

        for feature in raw["rows"]:
            attrs = feature.get("attributes", {})

            sg_code = attrs.get(fields["sg_code_21"])
            sg_code = str(sg_code).strip() if sg_code not in (None, "") else ""
            if not sg_code:
                stats["no_sg_code"] += 1
                continue

            market_value = self._safe_decimal(attrs.get(fields["market_value"]))
            if not market_value or market_value <= 0:
                stats["no_value"] += 1
                continue

            # Geometry is keyed on the scheme's code, so resolve position before
            # rewriting the code to identify an individual unit.
            scheme_base = sg_code
            unit_field = fields.get("scheme_unit_no")
            unit_code = self._unit_code(sg_code, attrs.get(unit_field)) if unit_field else None
            is_unit = unit_code is not None

            if has_own_geometry:
                centroid = feature.get("centroid") or {}
                lon, lat = centroid.get("x"), centroid.get("y")
                accuracy = "parcel_centroid"
            else:
                point = centroids.get(sg_code)
                accuracy = "parcel_centroid"
                if point is None:
                    parent = self._parent_parcel(sg_code)
                    if parent:
                        point = centroids.get(parent)
                        if point is not None:
                            accuracy = "parent_parcel"
                            stats["geocoded_parent"] += 1
                lon, lat = point if point else (None, None)

            if lon is None or lat is None:
                stats["no_geometry"] += 1
                continue

            erf_size = self._safe_decimal(attrs.get(fields["erf_size"]))
            if erf_size is not None and not (MIN_ERF_SIZE_SQ_M <= erf_size <= MAX_ERF_SIZE_SQ_M):
                stats["bad_erf_size"] += 1
                erf_size = None

            category = str(attrs.get(fields["category"]) or "")
            erf_number = attrs.get(fields.get("erf_number", ""))

            rows.append(
                {
                    "sg_code_21": (unit_code or sg_code)[:21],
                    "scheme_base": scheme_base,
                    "is_unit": is_unit,
                    "property_type": self._infer_property_type(
                        category, str(attrs.get(fields.get("use_category", ""), "") or "")
                    ),
                    "latitude": Decimal(str(round(lat, 7))),
                    "longitude": Decimal(str(round(lon, 7))),
                    "location_accuracy": accuracy,
                    "erf_size_sq_m": erf_size,
                    "market_value": market_value,
                    "category": category[:50],
                    "erf_number": str(erf_number)[:50] if erf_number is not None else None,
                    "valuation_date": self._epoch_to_date(
                        attrs.get(fields.get("valuation_date", ""))
                    ),
                }
            )

        self.stats = stats
        if rows:
            df = self._deduplicate(pl.DataFrame(rows)).drop("scheme_base", "is_unit")
            # Indexed after deduplication so multi-part parcels are placed at the
            # mean of their polygons rather than at whichever part came first.
            df = self._add_h3_indices(df)
        else:
            # An all-dropped batch still has to return the loader's columns.
            df = pl.DataFrame(schema=dict.fromkeys(OUTPUT_COLUMNS, pl.Null))
        logger.info(
            "Transformed %d rows (dropped: %d no SG code, %d no value, %d no geometry, "
            "%d sectional-title scheme parents; merged %d multi-polygon rows; "
            "%d erf sizes nulled as implausible, %d geocoded via parent parcel)",
            df.height,
            stats["no_sg_code"],
            stats["no_value"],
            stats["no_geometry"],
            stats.get("scheme_parents_dropped", 0),
            stats.get("multipolygon_rows_merged", 0),
            stats["bad_erf_size"],
            stats["geocoded_parent"],
        )
        return df

    def _epoch_to_date(self, value: Any) -> date:
        """ArcGIS returns dates as epoch milliseconds."""
        if isinstance(value, int | float) and value > 0:
            try:
                return datetime.fromtimestamp(value / 1000, tz=UTC).date()
            except (ValueError, OSError, OverflowError):
                pass
        return date(self.config["roll_year"], 7, 1)

    def _safe_decimal(self, val: Any) -> Decimal | None:
        if val is None:
            return None
        try:
            return Decimal(str(val).replace(" ", "").replace(",", ""))
        except (ValueError, TypeError, InvalidOperation):
            return None

    def _infer_property_type(self, category: str, use_category: str = "") -> str:
        # A rating category that says the plot is vacant settles it, before codes
        # or use words. "VACANT LAND - RESIDENTIAL" and "Residential Vacant" name a
        # use AND say the plot is empty, and when vacancy was checked last the use
        # words claimed them first: 6,006 plots were loaded as built — 5,706
        # empty stands as houses (3,031 Mossel Bay, 2,675 Theewaterskloof) and
        # 300 vacant business and industrial plots as built ones. Only the rating category is read here —
        # it is what the database stores, so migration 020 can apply exactly this
        # rule to rows already loaded. The land-use name joins in below, as before.
        if "VACANT" in category.upper().split():
            return "vacant_land"

        cat = f"{category} {use_category}".upper()
        words = set(cat.split())

        # Coded categories are unambiguous, so read them before falling back to
        # word matching on free text.
        for token in words:
            if len(token) == 6 and token[:3] in CATEGORY_CODE_PREFIXES:
                if token.endswith("VAC"):
                    return "vacant_land"
                return CATEGORY_CODE_PREFIXES[token[:3]]
        if "SECTIONAL" in cat or "APARTMENT" in cat or "FLAT" in words:
            return "apartment"
        if "RESIDENTIAL" in cat or "HOUSE" in words or "WOON" in cat:
            return "house"
        if "COMMERCIAL" in cat or "BUSINESS" in cat or "RETAIL" in words or "OFFICE" in words:
            return "commercial"
        if "INDUSTRIAL" in cat or "FACTORY" in words or "WAREHOUSE" in words:
            return "industrial"
        if "AGRICULT" in cat or "FARM" in words or "LANDBOU" in cat:
            return "farm"
        if "VACANT" in words or "LAND" in words:
            return "vacant_land"
        return "other"

    # --------------------------------------------------------------------- load

    def load(self, df: pl.DataFrame) -> int:
        if df.height == 0:
            logger.warning("No valuation data to load")
            return 0

        existing_props = {
            code: prop_id for code, prop_id in self.db.query(Property.sg_code_21, Property.id).all()
        }
        existing_vals = {
            prop_id
            for (prop_id,) in self.db.query(PropertyValuation.property_id)
            .filter(PropertyValuation.source == self.source_tag)
            .all()
        }

        count = 0
        for row in df.iter_rows(named=True):
            prop_id = existing_props.get(row["sg_code_21"])

            if prop_id is None:
                prop = Property(
                    sg_code_21=row["sg_code_21"],
                    property_type=row["property_type"],
                    erf_number=row["erf_number"],
                    latitude=row["latitude"],
                    longitude=row["longitude"],
                    location=f"SRID=4326;POINT({row['longitude']} {row['latitude']})",
                    location_accuracy=row["location_accuracy"],
                    h3_8=row["h3_8"],
                    h3_9=row["h3_9"],
                    h3_10=row["h3_10"],
                    erf_size_sq_m=row["erf_size_sq_m"],
                )
                self.db.add(prop)
                self.db.flush()
                prop_id = prop.id
                existing_props[row["sg_code_21"]] = prop_id

            if prop_id in existing_vals:
                continue

            self.db.add(
                PropertyValuation(
                    property_id=prop_id,
                    valuation_date=row["valuation_date"],
                    market_value=row["market_value"],
                    source=self.source_tag,
                    roll_year=self.config["roll_year"],
                    category=row["category"],
                )
            )
            existing_vals.add(prop_id)
            count += 1

        self.db.commit()
        logger.info("Loaded %d valuations from %s", count, self.config["name"])
        return count


class OudtshoornValuationRollPipeline(ValuationRollPipeline):
    def __init__(self, db: Session):
        super().__init__(db, municipality="oudtshoorn")


class TheewaterskloofValuationRollPipeline(ValuationRollPipeline):
    def __init__(self, db: Session):
        super().__init__(db, municipality="theewaterskloof")


class MosselBayValuationRollPipeline(ValuationRollPipeline):
    def __init__(self, db: Session):
        super().__init__(db, municipality="mosselbay")


class HessequaValuationRollPipeline(ValuationRollPipeline):
    def __init__(self, db: Session):
        super().__init__(db, municipality="hessequa")
