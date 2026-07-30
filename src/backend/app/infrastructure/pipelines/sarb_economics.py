import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import httpx
import polars as pl
from app.core.config import settings
from app.infrastructure.db.models.analytics import EconomicIndicator
from app.infrastructure.pipelines.base import BasePipeline

logger = logging.getLogger(__name__)

SARB_INDICATORS = {
    "repo_rate": {
        "name": "SARB Repo Rate",
        "frequency": "daily",
        "bp_code": "KBP1485M",
    },
    "prime_rate": {
        "name": "Prime Lending Rate",
        "frequency": "daily",
        "bp_code": "KBP1487M",
    },
    "cpi_headline": {
        "name": "CPI Headline Inflation (YoY)",
        "frequency": "monthly",
        "bp_code": "KBP7038M",
    },
    "cpi_core": {
        "name": "CPI Core Inflation (YoY)",
        "frequency": "monthly",
        "bp_code": "KBP7039M",
    },
    "producer_inflation": {
        "name": "PPI Inflation (YoY)",
        "frequency": "monthly",
        "bp_code": "KBP7100M",
    },
    "usd_zar": {
        "name": "USD/ZAR Exchange Rate",
        "frequency": "daily",
        "bp_code": "KBP5323M",
    },
    "gdp_growth": {
        "name": "GDP Growth (YoY)",
        "frequency": "quarterly",
        "bp_code": "KBP6006M",
    },
    "m3_money_supply": {
        "name": "M3 Money Supply Growth",
        "frequency": "monthly",
        "bp_code": "KBP1378M",
    },
}


class SARBEconomicPipeline(BasePipeline):
    quality_suites = ["economics"]
    """
    Fetch economic indicators from the South African Reserve Bank.

    Uses the SARB web API to download time series data for key economic
    indicators: repo rate, prime rate, CPI, PPI, exchange rates, GDP.

    Data is loaded into the economic_indicators table for use by ML models
    and the dashboard.
    """

    def __init__(self, db):
        super().__init__(db)
        self.api_base = settings.sarb_api_base_url
        self.client = httpx.Client(timeout=30.0)

    def extract(self) -> dict[str, list[dict]]:
        all_data = {}
        for code, info in SARB_INDICATORS.items():
            try:
                records = self._fetch_timeseries(info["bp_code"])
                all_data[code] = records
                logger.info(f"Fetched {len(records)} records for {code}")
            except Exception as e:
                logger.warning(f"Failed to fetch {code}: {e}")
                all_data[code] = []
        return all_data

    def _fetch_timeseries(self, bp_code: str) -> list[dict]:
        url = f"{self.api_base}/WebIndicators/GetTimeseriesData"
        params = {"bpCode": bp_code}
        response = self.client.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        records = []
        for item in data if isinstance(data, list) else data.get("data", []):
            try:
                records.append(
                    {
                        "date": item.get("Date", item.get("Period")),
                        "value": item.get("Value", item.get("value")),
                        "name": item.get("Name", item.get("name", bp_code)),
                        "timeseries_code": item.get("TimeseriesCode", bp_code),
                    }
                )
            except (ValueError, TypeError):
                continue
        return records

    def transform(self, raw: dict[str, list[dict]]) -> pl.DataFrame:
        rows = []
        for code, records in raw.items():
            info = SARB_INDICATORS[code]
            for record in records:
                try:
                    parsed_date = self._parse_date(record["date"])
                    if parsed_date and record["value"] is not None:
                        rows.append(
                            {
                                "indicator_code": code,
                                "indicator_name": info["name"],
                                "value": Decimal(str(record["value"])),
                                "date": parsed_date,
                                "frequency": info["frequency"],
                                "source": "SARB",
                            }
                        )
                except (ValueError, TypeError) as e:
                    logger.debug(f"Skipping record: {e}")

        df = pl.DataFrame(rows)
        if df.height > 0:
            df = df.unique(subset=["indicator_code", "date"], keep="last")
            df = df.sort(["indicator_code", "date"])
        return df

    def _parse_date(self, d: Any) -> date | None:
        if not d:
            return None
        if isinstance(d, str):
            for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y/%m/%d", "%d-%m-%Y"):
                try:
                    return datetime.strptime(d[:10], fmt).date()
                except ValueError:
                    continue
            try:
                from dateutil import parser as dateparser

                return dateparser.parse(d).date()
            except (ImportError, ValueError):
                return None
        if isinstance(d, datetime):
            return d.date()
        if isinstance(d, date):
            return d
        return None

    def load(self, df: pl.DataFrame) -> int:
        if df.height == 0:
            logger.warning("No economic data to load")
            return 0

        count = 0
        for row in df.iter_rows(named=True):
            existing = (
                self.db.query(EconomicIndicator)
                .filter(
                    EconomicIndicator.indicator_code == row["indicator_code"],
                    EconomicIndicator.date == row["date"],
                )
                .first()
            )
            if not existing:
                indicator = EconomicIndicator(
                    indicator_code=row["indicator_code"],
                    indicator_name=row["indicator_name"],
                    value=row["value"],
                    date=row["date"],
                    frequency=row["frequency"],
                    source=row["source"],
                )
                self.db.add(indicator)
                count += 1

        self.db.commit()
        logger.info(f"Loaded {count} new economic indicator records")
        return count
