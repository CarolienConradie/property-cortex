import logging

import httpx
import polars as pl
from app.infrastructure.db.models.analytics import CrimeRecord
from app.infrastructure.pipelines.base import BasePipeline

logger = logging.getLogger(__name__)

SAPS_URLS = {
    "annual_2023_24": "https://www.saps.gov.za/services/downloads/2023-2024%20_Annual_WEB.pdf",
    "q4_2024_25": "https://www.saps.gov.za/services/downloads/2024-2025_Q4_crime_stats.pdf",
    "q3_2024_25": "https://www.saps.gov.za/services/downloads/2024-2025_Q3_crime_stats.pdf",
    "q2_2024_25": "https://www.saps.gov.za/services/downloads/2024-2025_Q2_crime_stats.pdf",
    "q1_2024_25": "https://www.saps.gov.za/services/downloads/2024-2025_Q1_crime_stats.pdf",
}


CRIME_CATEGORIES = [
    "Murder",
    "Sexual Offences",
    "Attempted Murder",
    "Assault with the intent to inflict grievous bodily harm",
    "Common Assault",
    "Robbery with aggravating circumstances",
    "Robbery at residential premises",
    "Robbery at non-residential premises",
    "Carjacking",
    "Truck hijacking",
    "Robbery of cash in transit",
    "Bank robbery",
    "Drug-related crime",
    "Driving under the influence of alcohol or drugs",
    "Malicious damage to property",
    "Burglary at residential premises",
    "Burglary at non-residential premises",
    "Theft of motor vehicle and motorcycle",
    "Theft out of or from motor vehicle",
    "Stock theft",
    "Arson",
]


class SAPSCrimePipeline(BasePipeline):
    quality_suites = ["crime"]
    """
    ETL pipeline for SAPS crime statistics.

    Downloads quarterly crime statistics from the SAPS website and
    loads them into the crime_records table. Uses the cleaned dataset
    from GitHub (afrith/crime-stats) as primary source when available,
    with SAPS PDFs as backup.

    Crime data is at police station (precinct) level, which we map
    to suburbs for neighbourhood-level analysis.
    """

    def __init__(self, db):
        super().__init__(db)
        self.http_client = httpx.Client(timeout=30.0, verify=False)

    def extract(self) -> pl.DataFrame:
        logger.info("Extracting SAPS crime statistics...")
        csv_data = self._try_github_source()
        if csv_data is not None:
            logger.info(f"Loaded {len(csv_data)} crime records from GitHub")
            return csv_data
        logger.warning("GitHub source unavailable, trying SAPS direct download...")
        return self._try_saps_direct()

    def _try_github_source(self) -> pl.DataFrame | None:
        urls = [
            "https://media.githubusercontent.com/media/afrith/crime-stats/main/crime-stats.csv",
        ]
        for url in urls:
            try:
                resp = self.http_client.get(url, timeout=60)
                resp.raise_for_status()
                content = resp.text
                import io

                df = pl.read_csv(io.StringIO(content), infer_schema_length=0, ignore_errors=True)
                if df.height > 0:
                    logger.info(f"Loaded {df.height} records from {url}")
                    return df
            except Exception as e:
                logger.debug(f"Failed to load {url}: {e}")
        return None

    def _try_saps_direct(self) -> pl.DataFrame:
        logger.warning("SAPS direct download not yet implemented for PDF extraction")
        return pl.DataFrame(
            {
                "police_station": [],
                "crime_category": [],
                "incident_count": [],
                "year": [],
                "quarter": [],
            }
        )

    def transform(self, raw: pl.DataFrame) -> pl.DataFrame:
        if raw.height == 0:
            logger.warning("No crime data to transform")
            return raw

        logger.info("Transforming crime data...")
        columns = raw.columns
        col_map = {c.lower().replace(" ", "_"): c for c in columns}

        station_col = next(
            (
                col_map[c]
                for c in ["police_station", "station", "precinct", "station_name"]
                if c in col_map
            ),
            None,
        )
        category_col = next(
            (
                col_map[c]
                for c in ["crime_name", "crime_category", "category", "crime_type", "offence"]
                if c in col_map
            ),
            None,
        )
        count_col = next(
            (
                col_map[c]
                for c in ["crime_count", "incident_count", "count", "incidents", "total", "cases"]
                if c in col_map
            ),
            None,
        )
        year_col = next(
            (col_map[c] for c in ["year", "financial_year", "fy"] if c in col_map), None
        )
        month_col = next((col_map[c] for c in ["month", "report_month"] if c in col_map), None)
        quarter_col = next((col_map[c] for c in ["quarter", "qtr"] if c in col_map), None)

        if not all([station_col, category_col, count_col, year_col]):
            logger.error(f"Cannot map columns: {columns}")
            return pl.DataFrame()

        df = raw.rename(
            {
                station_col: "police_station",
                category_col: "crime_category",
                count_col: "incident_count",
                year_col: "year",
            }
        )
        if month_col:
            df = df.rename({month_col: "month"})
        if quarter_col:
            df = df.rename({quarter_col: "quarter"})

        df = df.with_columns(
            [
                pl.col("incident_count").cast(pl.Int64, strict=False).fill_null(0),
                pl.col("year").cast(pl.Int32, strict=False),
            ]
        )

        if "month" in df.columns:
            df = df.with_columns(pl.col("month").cast(pl.Int32, strict=False))
        if "quarter" not in df.columns:
            df = df.with_columns(pl.lit(None).alias("quarter"))

        df = df.filter(
            pl.col("incident_count") >= 0,
            pl.col("year") >= 2015,
            pl.col("police_station").is_not_null(),
        )

        logger.info(f"Transformed {df.height} crime records")
        return df

    def load(self, df: pl.DataFrame) -> int:
        if df.height == 0:
            logger.warning("No crime data to load")
            return 0

        import uuid

        from sqlalchemy import insert

        deleted = self.db.query(CrimeRecord).delete()
        self.db.commit()
        logger.info(f"Deleted {deleted} existing crime records")

        records = []
        for row in df.iter_rows(named=True):
            records.append(
                {
                    "id": uuid.uuid4(),
                    "police_station": row["police_station"],
                    "police_station_code": row.get("station_code"),
                    "crime_category": row["crime_category"],
                    "incident_count": int(row["incident_count"]),
                    "year": int(row["year"]),
                    "quarter": int(row["quarter"]) if row.get("quarter") else None,
                    "month": int(row["month"]) if row.get("month") else None,
                }
            )

        batch_size = 50000
        count = 0
        for i in range(0, len(records), batch_size):
            batch = records[i : i + batch_size]
            self.db.execute(insert(CrimeRecord), batch)
            self.db.commit()
            count += len(batch)
            logger.info(f"Loaded {count}/{len(records)} crime records...")

        logger.info(f"Loaded {count} crime records")
        return count
