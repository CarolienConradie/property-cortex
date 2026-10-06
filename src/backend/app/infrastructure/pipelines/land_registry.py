"""
UK ingest: HM Land Registry Price Paid Data.

South Africa's valuation rolls hit a hard ceiling — they publish land extent and
use category and nothing else, so the model has no floor area, no room count and
no build year to work with, and no free source of transaction prices exists. The
UK publishes both halves openly:

  Price Paid   every residential sale in England & Wales since 1995, free bulk
               CSV under the Open Government Licence
  EPC register floor area, rooms, build year (a separate ingest, not this one)

Two things differ from the South African pipeline and matter for interpretation:

1. The target is a **sale price**, not a municipal valuation. These are different
   quantities and their accuracy numbers are not comparable like for like.
2. Price Paid carries no coordinates, only postcodes, so positions come from
   postcodes.io rather than from the source itself.

    PYTHONPATH=src/backend python scripts/load_land_registry.py
"""

import csv
import hashlib
import logging
from collections.abc import Collection
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import h3
import polars as pl
from app.infrastructure.db.models.property import Property, PropertyValuation
from app.infrastructure.pipelines.base import BasePipeline
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

COUNTRY_CODE = "GB"

PRICE_PAID_URL = (
    "http://prod.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com/pp-2024.csv"
)
DEFAULT_CSV = Path("data/raw/uk/pp-2024.csv")
COMPLETE_CSV = Path("data/raw/uk/pp-complete.csv")
HISTORY_CSV = Path("data/raw/uk/pp-history-districts.csv")

# How many postcodes to resolve per SQL round trip against postcode_lookup.
ONSPD_LOOKUP_BATCH = 20_000

# Six districts chosen for spread rather than convenience. Coastal appears at
# BOTH ends of the price range — Brighton is the dearest and Blackpool the
# cheapest — so distance to coast cannot trivially work here the way it does in
# the Western Cape, where the ranking was monotonic. That is the point: a feature
# that only works because of one region's geography is not a feature.
DISTRICTS = {
    # The original six, chosen so coastal sits at BOTH ends of the price range —
    # Brighton dearest, Blackpool cheapest — so distance to coast could not
    # trivially work here the way it does in the Western Cape, where the ranking
    # was monotonic. A feature that only works because of one region's geography
    # is not a feature.
    "BRIGHTON AND HOVE": "coastal",
    "BOURNEMOUTH, CHRISTCHURCH AND POOLE": "coastal",
    "YORK": "inland",
    "CORNWALL": "coastal",
    "CITY OF KINGSTON UPON HULL": "estuary",
    "BLACKPOOL": "coastal",
    # Added for coverage rather than contrast. Six districts made a sound
    # modelling experiment but a thin product: they were 3.4% of England and
    # Wales' sales and excluded almost everywhere people actually buy.
    #
    # These are values from Price Paid's DISTRICT column (index 12), not its
    # COUNTY column (index 13). The two are easy to confuse — "Greater London",
    # "Kent" and "West Yorkshire" are counties and appear nowhere in the district
    # column, so filtering on them silently matches nothing at all.
    "LEEDS": "metropolitan",
    "BIRMINGHAM": "metropolitan",
    "SHEFFIELD": "metropolitan",
    "LIVERPOOL": "metropolitan",
    "BRADFORD": "metropolitan",
    "NORTH YORKSHIRE": "county",
    "COUNTY DURHAM": "county",
    "SOMERSET": "county",
    "WILTSHIRE": "county",
    "BUCKINGHAMSHIRE": "county",
}

# Price Paid is published without a header row; these are its columns in order.
COLUMNS = [
    "transaction_id",
    "price",
    "date_of_transfer",
    "postcode",
    "property_type",
    "old_new",
    "duration",
    "paon",
    "saon",
    "street",
    "locality",
    "town_city",
    "district",
    "county",
    "ppd_category",
    "record_status",
]

PROPERTY_TYPES = {
    "D": "house",  # detached
    "S": "house",  # semi-detached
    "T": "house",  # terraced
    "F": "apartment",  # flat / maisonette
    "O": "other",
}

H3_RESOLUTIONS = (8, 9, 10)

# Price Paid includes some non-market transfers; category B covers repossessions,
# buy-to-lets and transfers not at full market value, which would teach the model
# the wrong relationship.
MARKET_CATEGORY = "A"


class LandRegistryPipeline(BasePipeline):
    quality_suites = ["valuation"]

    """Load UK residential sale prices, geocoded by postcode."""

    def __init__(
        self,
        db: Session,
        csv_path: Path | None = None,
        year: int = 2024,
        districts: Collection[str] | None = DISTRICTS,
    ):
        super().__init__(db)
        self.csv_path = Path(csv_path) if csv_path else DEFAULT_CSV
        self.year = year
        # None means "every district in the file" — all of England and Wales.
        self.districts = districts
        self.stats: dict[str, int] = {}

    @property
    def source_tag(self) -> str:
        return f"land_registry_{self.year}"

    # ------------------------------------------------------------------ extract

    def extract(self) -> list[dict]:
        if not self.csv_path.exists():
            raise FileNotFoundError(
                f"{self.csv_path} not found. Download it first:\n  curl -L -o {self.csv_path} "
                f"{PRICE_PAID_URL}"
            )

        logger.info("reading %s...", self.csv_path)
        rows: list[dict] = []
        skipped_district = skipped_category = 0
        with self.csv_path.open(newline="", encoding="utf-8", errors="replace") as handle:
            for raw in csv.reader(handle):
                if len(raw) < len(COLUMNS):
                    continue
                # The multi-year extract is written with a header row; the raw
                # yearly files from Land Registry are not.
                if raw[0] == COLUMNS[0]:
                    continue
                record = dict(zip(COLUMNS, raw, strict=False))
                # `districts=None` loads all of England and Wales. The named
                # subset remains available for a fast local run — the full file
                # is 5.5GB and ~30m transactions.
                if self.districts is not None and record["district"] not in self.districts:
                    skipped_district += 1
                    continue
                if record["ppd_category"] != MARKET_CATEGORY:
                    skipped_category += 1
                    continue
                rows.append(record)

        logger.info(
            "  %d sales in scope (%d outside chosen districts, %d non-market transfers)",
            len(rows),
            skipped_district,
            skipped_category,
        )
        if self.districts is None:
            logger.info("  loading all districts (England and Wales)")
        return rows

    # ---------------------------------------------------------------- geocoding

    def geocode(self, postcodes: list[str]) -> dict[str, tuple[float, float]]:
        """
        Resolve postcodes to coordinates from the local ONS Postcode Directory.

        This used to call postcodes.io in batches of 100, which is reasonable for
        a few districts and impossible for a country: England and Wales hold ~2.4m
        live postcodes, so a national load would be ~24,000 HTTP round trips
        against a free service. `scripts/load_onspd.py` loads the same underlying
        data (Code-Point Open, Open Government Licence) once, and this becomes a
        single indexed join.

        Postcodes are matched with whitespace stripped, because Price Paid writes
        "BN1 1AA" and the directory stores several spacings of the same code.
        """
        unique = sorted({p.strip().upper().replace(" ", "") for p in postcodes if p and p.strip()})
        if not unique:
            return {}
        logger.info("geocoding %d distinct postcodes from ONSPD...", len(unique))

        exists = self.db.execute(
            text("SELECT to_regclass('public.postcode_lookup') IS NOT NULL")
        ).scalar()
        if not exists:
            raise RuntimeError(
                "postcode_lookup is missing. Build it first:\n"
                "  PYTHONPATH=src/backend python scripts/load_onspd.py"
            )

        located: dict[str, tuple[float, float]] = {}
        for start in range(0, len(unique), ONSPD_LOOKUP_BATCH):
            chunk = unique[start : start + ONSPD_LOOKUP_BATCH]
            rows = self.db.execute(
                text(
                    """
                    SELECT postcode, latitude, longitude
                    FROM postcode_lookup
                    WHERE postcode = ANY(:codes) AND latitude IS NOT NULL
                    """
                ),
                {"codes": chunk},
            )
            for row in rows:
                located[row.postcode] = (row.longitude, row.latitude)

        logger.info("  resolved %d / %d postcodes", len(located), len(unique))
        return located

    # ---------------------------------------------------------------- transform

    def transform(self, raw: list[dict]) -> pl.DataFrame:
        located = self.geocode([r["postcode"] for r in raw])

        def lookup(postcode: str) -> tuple[float, float] | None:
            return located.get(postcode.strip().upper().replace(" ", ""))

        stats = dict.fromkeys(("no_postcode", "not_geocoded", "no_price"), 0)
        rows: list[dict[str, Any]] = []

        for record in raw:
            postcode = record["postcode"].strip()
            if not postcode:
                stats["no_postcode"] += 1
                continue
            point = lookup(postcode)
            if not point:
                stats["not_geocoded"] += 1
                continue

            price = self._safe_decimal(record["price"])
            if not price or price <= 0:
                stats["no_price"] += 1
                continue

            lon, lat = point
            rows.append(
                {
                    # Keyed by ADDRESS, not by transaction. One address sells
                    # repeatedly, and those repeat sales are the only honest
                    # measure of how a property's value actually changed — a
                    # transaction-keyed row set cannot express that.
                    "sg_code_21": self._address_key(record),
                    "transaction_id": record["transaction_id"].strip("{}"),
                    "property_type": PROPERTY_TYPES.get(record["property_type"], "other"),
                    "latitude": Decimal(str(round(lat, 7))),
                    "longitude": Decimal(str(round(lon, 7))),
                    "location_accuracy": "postcode_centroid",
                    "postcode": postcode,
                    "erf_size_sq_m": None,  # Price Paid carries no land extent
                    "market_value": price,
                    "category": record["district"][:50],
                    "erf_number": (record["paon"] or "")[:50] or None,
                    "valuation_date": self._parse_date(record["date_of_transfer"]),
                    **{f"h3_{r}": h3.latlng_to_cell(lat, lon, r) for r in H3_RESOLUTIONS},
                }
            )

        self.stats = stats
        df = pl.DataFrame(rows)
        if df.height:
            # Every SALE is kept — repeat sales at one address are the point.
            # Only exact duplicate transactions are dropped.
            df = df.unique(subset=["transaction_id"], keep="first")

        logger.info(
            "transformed %d sales (dropped: %d no postcode, %d not geocoded, %d no price)",
            df.height,
            stats["no_postcode"],
            stats["not_geocoded"],
            stats["no_price"],
        )
        return df

    @staticmethod
    def _address_key(record: dict) -> str:
        """
        Stable identifier for a physical address.

        Price Paid identifies an address by postcode plus PAON (house number or
        name) and SAON (flat/unit). Hashed because the concatenation regularly
        exceeds the column width, and prefixed so a UK key is recognisable.
        """
        parts = "|".join(
            (record.get(field) or "").strip().upper() for field in ("postcode", "paon", "saon")
        )
        return "GB-" + hashlib.sha1(parts.encode()).hexdigest()

    def _parse_date(self, value: str) -> date:
        try:
            return datetime.strptime(value.split(" ")[0], "%Y-%m-%d").date()
        except (ValueError, AttributeError):
            return date(self.year, 7, 1)

    def _safe_decimal(self, value: Any) -> Decimal | None:
        try:
            return Decimal(str(value).replace(",", "").strip())
        except (ValueError, TypeError, InvalidOperation):
            return None

    # --------------------------------------------------------------------- load

    def load(self, df: pl.DataFrame) -> int:
        if df.height == 0:
            logger.warning("no UK sales to load")
            return 0

        # One Property per address; one PropertyValuation per sale at it.
        properties = {
            code: pid
            for code, pid in self.db.query(Property.sg_code_21, Property.id)
            .filter(Property.country_code == COUNTRY_CODE)
            .all()
        }
        existing_sales = {
            (pid, d, v)
            for pid, d, v in self.db.query(
                PropertyValuation.property_id,
                PropertyValuation.valuation_date,
                PropertyValuation.market_value,
            )
            .filter(PropertyValuation.source.like("land_registry_%"))
            .all()
        }

        new_properties = new_sales = 0
        # Newest first, so an address's stored attributes reflect its latest sale.
        for row in df.sort("valuation_date", descending=True).iter_rows(named=True):
            prop_id = properties.get(row["sg_code_21"])
            if prop_id is None:
                prop = Property(
                    sg_code_21=row["sg_code_21"],
                    country_code=COUNTRY_CODE,
                    property_type=row["property_type"],
                    erf_number=row["erf_number"],
                    latitude=row["latitude"],
                    longitude=row["longitude"],
                    location=f"SRID=4326;POINT({row['longitude']} {row['latitude']})",
                    location_accuracy=row["location_accuracy"],
                    postcode=row["postcode"],
                    h3_8=row["h3_8"],
                    h3_9=row["h3_9"],
                    h3_10=row["h3_10"],
                    erf_size_sq_m=row["erf_size_sq_m"],
                )
                self.db.add(prop)
                self.db.flush()
                prop_id = prop.id
                properties[row["sg_code_21"]] = prop_id
                new_properties += 1

            key = (prop_id, row["valuation_date"], row["market_value"])
            if key in existing_sales:
                continue
            self.db.add(
                PropertyValuation(
                    property_id=prop_id,
                    valuation_date=row["valuation_date"],
                    market_value=row["market_value"],
                    source=f"land_registry_{row['valuation_date'].year}",
                    roll_year=row["valuation_date"].year,
                    category=row["category"],
                )
            )
            existing_sales.add(key)
            new_sales += 1

            if new_sales % 20000 == 0:
                self.db.commit()
                logger.info("  %d sales at %d addresses...", new_sales, new_properties)

        self.db.commit()
        logger.info("loaded %d sales at %d new addresses", new_sales, new_properties)
        return new_sales
