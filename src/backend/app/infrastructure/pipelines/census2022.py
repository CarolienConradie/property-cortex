import csv
import io
import logging
from pathlib import Path
from typing import Any

import httpx
import polars as pl
from app.infrastructure.db.models.analytics import CensusData
from app.infrastructure.pipelines.base import BasePipeline
from sqlalchemy import text

logger = logging.getLogger(__name__)

CENSUS_CSV_URL = "https://www.statssa.gov.za/census2022/" "Census_2022_Ward_Level_Data.csv"

EXPECTED_COLUMNS = {
    "ward_code": ["ward_code", "ward id", "wardnumber", "ward"],
    "total_population": ["total_population", "population", "pop_total", "persons"],
    "household_count": ["household_count", "households", "hhlds", "households_total"],
    "female_pct": ["female_pct", "female_percentage", "female_%", "female"],
    "male_pct": ["male_pct", "male_percentage", "male_%", "male"],
    "employed_pct": ["employed_pct", "employed_%", "employment_rate", "employed"],
    "unemployed_pct": ["unemployed_pct", "unemployed_%", "unemployment_rate", "unemployed"],
    "no_schooling_pct": ["no_schooling_pct", "no_schooling_%", "no_schooling"],
    "matric_pct": ["matric_pct", "matric_%", "grade12", "matric"],
    "higher_edu_pct": ["higher_edu_pct", "higher_education_%", "higher_education", "tertiary"],
    "formal_dwelling_pct": ["formal_dwelling_pct", "formal_dwelling_%", "formal_dwelling"],
    "informal_dwelling_pct": ["informal_dwelling_pct", "informal_dwelling_%", "informal_dwelling"],
    "piped_water_pct": ["piped_water_pct", "piped_water_%", "piped_water"],
    "flush_toilet_pct": ["flush_toilet_pct", "flush_toilet_%", "flush_toilet"],
    "electricity_pct": ["electricity_pct", "electricity_%", "electricity_access"],
    "avg_household_income": [
        "avg_household_income",
        "average_income",
        "avg_income",
        "average_annual_income",
    ],
    "median_age": ["median_age", "median age", "median"],
}

COLUMN_MAP: dict[str, str] = {}


def _build_column_map(header_row: list[str]) -> dict[str, str]:
    header_lower = [h.strip().lower().replace(" ", "_") for h in header_row]
    mapping = {}
    for target, aliases in EXPECTED_COLUMNS.items():
        for alias in aliases:
            normalized = alias.lower().replace(" ", "_")
            if normalized in header_lower:
                idx = header_lower.index(normalized)
                mapping[target] = header_row[idx]
                break
    return mapping


def _parse_ward_code(raw: Any) -> str:
    ward = str(raw).strip().replace("'", "").replace('"', "")
    if ward.lower() in {"", "none", "nan", "null", "ward_code"}:
        return ""
    digits = "".join(c for c in ward if c.isdigit())
    if len(digits) >= 8:
        return digits[:8]
    return ward


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        cleaned = str(val).strip().replace(",", "").replace("%", "").replace(" ", "")
        return float(cleaned) if cleaned else None
    except (ValueError, TypeError):
        return None


def _safe_int(val: Any) -> int | None:
    f = _safe_float(val)
    return int(f) if f is not None else None


class Census2022Pipeline(BasePipeline):
    quality_suites = ["census"]
    """
    ETL pipeline for Census 2022 ward-level demographic data.

    Downloads ward-level CSV data from StatsSA (or reads from a local path),
    transforms demographic indicators, spatially joins wards to suburbs,
    and loads into the census_data table.

    Data sources (in priority order):
    1. Local CSV path specified via ``csv_path`` parameter
    2. StatsSA Census 2022 ward-level CSV download URL
    """

    def __init__(self, db, csv_path: str | Path | None = None):
        super().__init__(db)
        self.csv_path = Path(csv_path) if csv_path else None
        self.http_client = httpx.Client(timeout=120.0, follow_redirects=True)

    def extract(self) -> list[dict]:
        if self.csv_path and self.csv_path.exists():
            logger.info(f"Reading census data from local file: {self.csv_path}")
            return self._parse_csv(self.csv_path.read_text())

        logger.info(f"Downloading census data from {CENSUS_CSV_URL}...")
        try:
            resp = self.http_client.get(CENSUS_CSV_URL)
            resp.raise_for_status()
            return self._parse_csv(resp.text)
        except Exception as e:
            logger.warning(f"StatsSA download failed ({e}), trying Wazimap API...")
            return self._extract_from_wazimap()

    def _parse_csv(self, content: str) -> list[dict]:
        reader = csv.DictReader(io.StringIO(content))
        rows = list(reader)
        logger.info(f"Parsed {len(rows)} rows from CSV")

        if not rows:
            return rows

        global COLUMN_MAP
        COLUMN_MAP = _build_column_map(list(rows[0].keys()))
        logger.info(f"Column mapping: {COLUMN_MAP}")

        parsed = []
        for row in rows:
            ward = _parse_ward_code(row.get(COLUMN_MAP.get("ward_code", ""), ""))
            if not ward:
                continue
            parsed.append(
                {
                    "ward_code": ward,
                    "total_population": _safe_int(row.get(COLUMN_MAP.get("total_population", ""))),
                    "household_count": _safe_int(row.get(COLUMN_MAP.get("household_count", ""))),
                    "female_pct": _safe_float(row.get(COLUMN_MAP.get("female_pct", ""))),
                    "male_pct": _safe_float(row.get(COLUMN_MAP.get("male_pct", ""))),
                    "employed_pct": _safe_float(row.get(COLUMN_MAP.get("employed_pct", ""))),
                    "unemployed_pct": _safe_float(row.get(COLUMN_MAP.get("unemployed_pct", ""))),
                    "no_schooling_pct": _safe_float(
                        row.get(COLUMN_MAP.get("no_schooling_pct", ""))
                    ),
                    "matric_pct": _safe_float(row.get(COLUMN_MAP.get("matric_pct", ""))),
                    "higher_edu_pct": _safe_float(row.get(COLUMN_MAP.get("higher_edu_pct", ""))),
                    "formal_dwelling_pct": _safe_float(
                        row.get(COLUMN_MAP.get("formal_dwelling_pct", ""))
                    ),
                    "informal_dwelling_pct": _safe_float(
                        row.get(COLUMN_MAP.get("informal_dwelling_pct", ""))
                    ),
                    "piped_water_pct": _safe_float(row.get(COLUMN_MAP.get("piped_water_pct", ""))),
                    "flush_toilet_pct": _safe_float(
                        row.get(COLUMN_MAP.get("flush_toilet_pct", ""))
                    ),
                    "electricity_pct": _safe_float(row.get(COLUMN_MAP.get("electricity_pct", ""))),
                    "avg_household_income": _safe_float(
                        row.get(COLUMN_MAP.get("avg_household_income", ""))
                    ),
                    "median_age": _safe_float(row.get(COLUMN_MAP.get("median_age", ""))),
                }
            )

        logger.info(f"Extracted {len(parsed)} ward records with demographic data")
        return parsed

    def _extract_from_wazimap(self) -> list[dict]:
        logger.info("Extracting census data from Wazimap API...")
        wards_url = "https://api.wazimap.za.org.za/wards/"

        try:
            resp = self.http_client.get(wards_url, params={"page_size": 200})
            resp.raise_for_status()
            data = resp.json()

            rows = []
            for ward in data.get("results", []):
                rows.append(
                    {
                        "ward_code": ward.get("code", ""),
                        "total_population": ward.get("population_total"),
                        "household_count": ward.get("households_total"),
                        "female_pct": ward.get("female_percentage"),
                        "male_pct": ward.get("male_percentage"),
                        "employed_pct": None,
                        "unemployed_pct": None,
                        "avg_household_income": ward.get("income_average"),
                        "median_age": ward.get("median_age"),
                    }
                )
            logger.info(f"Wazimap returned {len(rows)} wards")
            return rows
        except Exception as e:
            logger.error(f"Wazimap API failed: {e}")
            return []

    def transform(self, raw: list[dict]) -> pl.DataFrame:
        if not raw:
            return pl.DataFrame()

        logger.info("Transforming census data with spatial ward-to-suburb mapping...")
        df = pl.DataFrame(raw)
        df = df.with_columns(
            pl.col("ward_code").cast(pl.Utf8),
            pl.lit(2022).alias("census_year"),
        )

        suburb_map = self._map_wards_to_suburbs(raw)
        suburb_df = pl.DataFrame(suburb_map)

        if suburb_df.height > 0:
            df = df.join(suburb_df, on="ward_code", how="left")

        logger.info(f"Transformed {df.height} census records")
        return df

    def _map_wards_to_suburbs(self, ward_records: list[dict]) -> list[dict]:
        ward_codes = [r["ward_code"] for r in ward_records if r.get("ward_code")]
        if not ward_codes:
            return []

        placeholders = ",".join(f"'{w}'" for w in ward_codes)
        sql = text(
            f"""
            SELECT DISTINCT ON (cd.ward_code)
                cd.ward_code,
                s.code AS suburb_code,
                s.municipality_code,
                s.province_code
            FROM (VALUES {placeholders}) AS cd(ward_code)
            LEFT JOIN suburbs s ON ST_Intersects(
                s.geometry,
                (SELECT ST_Centroid(geom) FROM ward_geometries wg WHERE wg.ward_code = cd.ward_code LIMIT 1)
            )
        """
        )
        try:
            result = self.db.execute(sql).mappings().all()
            return [dict(r) for r in result]
        except Exception as e:
            logger.warning(f"Ward-to-suburb mapping failed: {e}")
            return []

    def load(self, df: pl.DataFrame) -> int:
        if df.height == 0:
            logger.warning("No census data to load")
            return 0

        count = 0
        for row in df.iter_rows(named=True):
            existing = (
                self.db.query(CensusData)
                .filter(
                    CensusData.ward_code == row["ward_code"],
                    CensusData.census_year == 2022,
                )
                .first()
            )
            if existing:
                continue

            record = CensusData(
                ward_code=row["ward_code"],
                suburb_code=row.get("suburb_code"),
                municipality_code=row.get("municipality_code"),
                province_code=row.get("province_code"),
                total_population=row.get("total_population"),
                household_count=row.get("household_count"),
                female_pct=row.get("female_pct"),
                male_pct=row.get("male_pct"),
                employed_pct=row.get("employed_pct"),
                unemployed_pct=row.get("unemployed_pct"),
                no_schooling_pct=row.get("no_schooling_pct"),
                matric_pct=row.get("matric_pct"),
                higher_edu_pct=row.get("higher_edu_pct"),
                formal_dwelling_pct=row.get("formal_dwelling_pct"),
                informal_dwelling_pct=row.get("informal_dwelling_pct"),
                piped_water_pct=row.get("piped_water_pct"),
                flush_toilet_pct=row.get("flush_toilet_pct"),
                electricity_pct=row.get("electricity_pct"),
                avg_household_income=row.get("avg_household_income"),
                median_age=row.get("median_age"),
                census_year=2022,
                source="statssa_census2022",
            )
            self.db.add(record)
            count += 1

            if count % 200 == 0:
                self.db.flush()

        self.db.commit()
        logger.info(f"Loaded {count} census records")

        updated = self._update_suburb_populations()
        logger.info(f"Updated population for {updated} suburbs")

        return count

    def _update_suburb_populations(self) -> int:
        sql = text(
            """
            UPDATE suburbs s
            SET
                population = (
                    SELECT SUM(cd.total_population)
                    FROM census_data cd
                    WHERE cd.suburb_code = s.code AND cd.census_year = 2022
                ),
                updated_at = NOW()
            WHERE s.code IN (
                SELECT DISTINCT cd.suburb_code
                FROM census_data cd
                WHERE cd.suburb_code IS NOT NULL AND cd.census_year = 2022
            )
        """
        )
        self.db.execute(sql)
        self.db.commit()
        return (
            self.db.execute(
                text(
                    "SELECT COUNT(*) FROM census_data WHERE suburb_code IS NOT NULL AND census_year = 2022"
                )
            ).scalar()
            or 0
        )
