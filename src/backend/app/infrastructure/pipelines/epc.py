"""
UK ingest: Energy Performance Certificates.

This is the piece that lifts the UK past South Africa's ceiling. Price Paid gives
transaction prices but no building attributes at all; EPC supplies the floor
area, habitable room count and construction age band that the model has been
missing in both countries. Roughly half of England and Wales' housing stock has
a certificate, and every sale since 2008 legally required one.

    Total floor area   TOTAL_FLOOR_AREA          m2, the single most valuable
                                                 missing attribute
    Rooms              NUMBER_HABITABLE_ROOMS
    Age                CONSTRUCTION_AGE_BAND
    Built form         BUILT_FORM                detached / semi / terrace type
    Efficiency         CURRENT_ENERGY_RATING     A-G

ACCESS: the service moved to GOV.UK and now requires a free account. Register at
https://get-energy-performance-data.communities.gov.uk/ and put the credentials
in the environment:

    export EPC_EMAIL="you@example.com"
    export EPC_API_KEY="..."
    PYTHONPATH=src/backend python scripts/load_epc.py

The pipeline refuses to run without them rather than silently producing a
half-populated table.
"""

import base64
import logging
import os
import time
from typing import Any

import httpx
import polars as pl
from app.infrastructure.pipelines.base import BasePipeline
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

API_URL = "https://epc.opendatacommunities.org/api/v1/domestic/search"
PAGE_SIZE = 5000

# Price Paid and EPC name the same places differently — Price Paid writes
# "CITY OF KINGSTON UPON HULL", EPC writes "Kingston upon Hull, City of". The
# mapping is explicit rather than fuzzy-matched because a near-miss would
# silently fetch nothing for that district and leave a sixth of the properties
# without floor area, looking exactly like missing data.
DISTRICT_TO_EPC_AUTHORITY = {
    "BRIGHTON AND HOVE": "Brighton and Hove",
    "BOURNEMOUTH, CHRISTCHURCH AND POOLE": "Bournemouth, Christchurch and Poole",
    "YORK": "York",
    "CORNWALL": "Cornwall",
    "CITY OF KINGSTON UPON HULL": "Kingston upon Hull, City of",
    "BLACKPOOL": "Blackpool",
    "LEEDS": "Leeds",
    "BIRMINGHAM": "Birmingham",
    "SHEFFIELD": "Sheffield",
    "LIVERPOOL": "Liverpool",
    "BRADFORD": "Bradford",
    "COUNTY DURHAM": "County Durham",
    "SOMERSET": "Somerset",
    "WILTSHIRE": "Wiltshire",
    "BUCKINGHAMSHIRE": "Buckinghamshire",
    # North Yorkshire became a unitary authority in 2023; EPC may still file
    # older certificates under the former district names (Harrogate, Scarborough
    # and so on), so this one may return less than the full stock.
    "NORTH YORKSHIRE": "North Yorkshire",
}

LOCAL_AUTHORITIES = list(DISTRICT_TO_EPC_AUTHORITY.values())

FIELDS = [
    "lmk-key",
    "address1",
    "postcode",
    "property-type",
    "built-form",
    "total-floor-area",
    "number-habitable-rooms",
    "number-heated-rooms",
    "construction-age-band",
    "current-energy-rating",
    "inspection-date",
]


class EPCCredentialsError(RuntimeError):
    """Raised when the free GOV.UK credentials have not been supplied."""


class EPCPipeline(BasePipeline):
    """Fetch EPC certificates and attach their attributes to UK properties."""

    def __init__(self, db: Session):
        super().__init__(db)
        self.email = os.environ.get("EPC_EMAIL", "").strip()
        self.api_key = os.environ.get("EPC_API_KEY", "").strip()
        self.http_client = httpx.Client(timeout=120.0)

    def _auth_header(self) -> dict[str, str]:
        if not self.email or not self.api_key:
            raise EPCCredentialsError(
                "EPC_EMAIL and EPC_API_KEY are not set. Register free at "
                "https://get-energy-performance-data.communities.gov.uk/ and export both. "
                "Without them this pipeline would load nothing and quietly leave floor "
                "area null, so it stops instead."
            )
        token = base64.b64encode(f"{self.email}:{self.api_key}".encode()).decode()
        return {"Authorization": f"Basic {token}", "Accept": "text/csv"}

    def extract(self) -> list[dict]:
        headers = self._auth_header()
        rows: list[dict] = []

        for authority in LOCAL_AUTHORITIES:
            logger.info("fetching EPC for %s...", authority)
            after: str | None = None
            fetched = 0
            while True:
                params: dict[str, Any] = {
                    "local-authority": authority,
                    "size": PAGE_SIZE,
                }
                if after:
                    params["search-after"] = after
                try:
                    response = self.http_client.get(API_URL, params=params, headers=headers)
                    if response.status_code == 401:
                        raise EPCCredentialsError(
                            "EPC rejected the credentials (401). Check EPC_EMAIL and EPC_API_KEY."
                        )
                    response.raise_for_status()
                except EPCCredentialsError:
                    raise
                except Exception as exc:
                    logger.warning("  %s failed: %s", authority, str(exc)[:90])
                    break

                body = response.text.strip()
                if not body:
                    break

                import csv
                import io

                chunk = list(csv.DictReader(io.StringIO(body)))
                if not chunk:
                    break
                rows.extend(chunk)
                fetched += len(chunk)
                after = response.headers.get("X-Next-Search-After")
                if not after or len(chunk) < PAGE_SIZE:
                    break
                time.sleep(0.5)

            logger.info("  %d certificates", fetched)

        logger.info("fetched %d EPC certificates in total", len(rows))
        return rows

    def transform(self, raw: list[dict]) -> pl.DataFrame:
        records = []
        for row in raw:
            postcode = (row.get("postcode") or "").strip().upper()
            address = (row.get("address1") or "").strip().upper()
            if not postcode:
                continue
            records.append(
                {
                    "postcode": postcode,
                    "address1": address,
                    "floor_area_sq_m": self._to_float(row.get("total-floor-area")),
                    "habitable_rooms": self._to_int(row.get("number-habitable-rooms")),
                    "heated_rooms": self._to_int(row.get("number-heated-rooms")),
                    "age_band": (row.get("construction-age-band") or "")[:50] or None,
                    "built_form": (row.get("built-form") or "")[:50] or None,
                    "energy_rating": (row.get("current-energy-rating") or "")[:2] or None,
                    "inspection_date": (row.get("inspection-date") or "")[:10] or None,
                }
            )

        df = pl.DataFrame(records)
        if df.height == 0:
            return df

        # A property can hold several certificates over the years; the most
        # recent inspection describes its current state.
        df = df.sort("inspection_date", descending=True).unique(
            subset=["postcode", "address1"], keep="first"
        )
        logger.info("transformed %d unique certificates", df.height)
        return df

    def load(self, df: pl.DataFrame) -> int:
        if df.height == 0:
            logger.warning("no EPC certificates to load")
            return 0

        self.db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS epc_certificates (
                    postcode VARCHAR(12) NOT NULL,
                    address1 VARCHAR(255) NOT NULL,
                    floor_area_sq_m DOUBLE PRECISION,
                    habitable_rooms INTEGER,
                    heated_rooms INTEGER,
                    age_band VARCHAR(50),
                    built_form VARCHAR(50),
                    energy_rating VARCHAR(2),
                    inspection_date VARCHAR(10),
                    PRIMARY KEY (postcode, address1)
                )
                """
            )
        )
        self.db.execute(text("TRUNCATE epc_certificates"))
        self.db.commit()

        rows = df.to_dicts()
        for start in range(0, len(rows), 5000):
            self.db.execute(
                text(
                    """
                    INSERT INTO epc_certificates
                        (postcode, address1, floor_area_sq_m, habitable_rooms, heated_rooms,
                         age_band, built_form, energy_rating, inspection_date)
                    VALUES
                        (:postcode, :address1, :floor_area_sq_m, :habitable_rooms, :heated_rooms,
                         :age_band, :built_form, :energy_rating, :inspection_date)
                    ON CONFLICT (postcode, address1) DO NOTHING
                    """
                ),
                rows[start : start + 5000],
            )
            self.db.commit()

        # Attach floor area to the properties themselves. Price Paid stores the
        # house number or name in erf_number, which is what EPC's address1
        # begins with, so the join is postcode plus a prefix match.
        attached = self.db.execute(
            text(
                """
                UPDATE properties p
                SET floor_area_sq_m = e.floor_area_sq_m,
                    bedrooms = NULLIF(e.habitable_rooms, 0)
                FROM epc_certificates e
                WHERE p.postcode = e.postcode
                  AND p.erf_number IS NOT NULL
                  AND upper(e.address1) LIKE upper(p.erf_number) || '%'
                  AND p.country_code = 'GB'
                """
            )
        ).rowcount
        self.db.commit()

        logger.info("loaded %d certificates, attached to %d properties", df.height, attached)
        return df.height

    @staticmethod
    def _to_float(value: Any) -> float | None:
        try:
            result = float(value)
            return result if result > 0 else None
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _to_int(value: Any) -> int | None:
        try:
            result = int(float(value))
            return result if result > 0 else None
        except (TypeError, ValueError):
            return None
