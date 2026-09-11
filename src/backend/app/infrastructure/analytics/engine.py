import logging
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
from app.core.config import settings

logger = logging.getLogger(__name__)


class AnalyticsEngine:
    """DuckDB-powered analytics engine for fast OLAP queries.

    Reads from feature store Parquet files and PostgreSQL tables,
    materializes dashboard aggregations, and provides a high-speed
    query interface for analytical workloads.
    """

    def __init__(self, db_path: str | None = None):
        self.db_path = Path(db_path or settings.duckdb_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: duckdb.DuckDBPyConnection | None = None

    @property
    def conn(self) -> duckdb.DuckDBPyConnection:
        if self._conn is None:
            self._conn = duckdb.connect(str(self.db_path))
            self._init_extensions()
            self._create_views()
        return self._conn

    def _init_extensions(self):
        self._conn.execute("INSTALL 'httpfs'")
        self._conn.execute("LOAD 'httpfs'")
        self._conn.execute("INSTALL 'json'")
        self._conn.execute("LOAD 'json'")
        logger.info("DuckDB extensions loaded (httpfs, json)")

    def _create_views(self):
        feature_store_path = Path("data/feature_store") / "property_features.parquet"
        if feature_store_path.exists():
            self._conn.execute(
                f"""
                CREATE OR REPLACE VIEW feature_store_view AS
                SELECT * FROM read_parquet('{feature_store_path}')
            """
            )
            logger.info("Created feature_store_view from Parquet")

    def refresh_from_postgres(self, table: str, columns: list[str] | None = None):
        """Pull a table from PostgreSQL into DuckDB via the postgres_scanner extension."""
        try:
            conn_str = str(settings.database_url)
            col_clause = ", ".join(columns) if columns else "*"
            # self.conn, not self._conn: the underscore attribute is None until
            # the property has opened the connection, so calling this before any
            # other analytics work raised AttributeError.
            self.conn.execute(
                f"""
                INSTALL 'postgres_scanner';
                LOAD 'postgres_scanner';
                CREATE OR REPLACE VIEW {table}_pg AS
                SELECT {col_clause}
                FROM postgres_scan('{conn_str}', 'public', '{table}');
            """
            )
            logger.info(f"Refreshed {table} from PostgreSQL")
        except Exception as e:
            # Only the exception type. settings.database_url carries the password
            # and is interpolated into the statement above, and DuckDB echoes the
            # offending statement in its error text — which the WARNING handler
            # then persists to system_logs.
            logger.warning("Postgres scan failed for %s: %s", table, type(e).__name__)

    def refresh_feature_store(self, parquet_path: str | None = None):
        path = parquet_path or "data/feature_store/property_features.parquet"
        if Path(path).exists():
            self.conn.execute(
                f"""
                CREATE OR REPLACE VIEW feature_store_view AS
                SELECT * FROM read_parquet('{path}')
            """
            )
            logger.info(f"Refreshed feature_store_view from {path}")

    def query(self, sql: str, params: dict[str, Any] | None = None) -> pd.DataFrame:
        return self.conn.execute(sql, params or {}).fetchdf()

    def query_json(self, sql: str, params: dict[str, Any] | None = None) -> list[dict]:
        return self.conn.execute(sql, params or {}).fetchall()

    def get_suburb_summary(self) -> pd.DataFrame:
        sql = """
            SELECT
                s.code,
                s.name,
                s.municipality_code,
                s.province_code,
                s.population,
                s.avg_income,
                s.walk_score,
                s.transit_score,
                s.crime_index,
                COUNT(DISTINCT p.id) AS property_count,
                AVG(p.erf_size_sq_m) AS avg_erf_size,
                AVG(p.bedrooms) AS avg_bedrooms,
                COUNT(DISTINCT a.id) AS amenity_count
            FROM suburbs s
            LEFT JOIN properties p ON p.suburb_code = s.code
            LEFT JOIN amenities a ON a.suburb_code = s.code
            GROUP BY s.code, s.name, s.municipality_code, s.province_code,
                     s.population, s.avg_income, s.walk_score, s.transit_score, s.crime_index
        """
        return self.query(sql)

    def get_market_aggregates(self) -> pd.DataFrame:
        sql = """
            SELECT
                p.suburb_code,
                s.name AS suburb_name,
                COUNT(ps.id) AS sale_count,
                AVG(ps.sale_price) AS avg_sale_price,
                MEDIAN(ps.sale_price) AS median_sale_price,
                MIN(ps.sale_price) AS min_sale_price,
                MAX(ps.sale_price) AS max_sale_price,
                PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY ps.sale_price) AS q1_price,
                PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY ps.sale_price) AS q3_price,
                AVG(pv.market_value) AS avg_valuation,
                COUNT(DISTINCT rl.id) FILTER (WHERE rl.is_active) AS active_rentals,
                AVG(rl.monthly_rent) AS avg_rent
            FROM properties p
            JOIN suburbs s ON s.code = p.suburb_code
            LEFT JOIN property_sales ps ON ps.property_id = p.id
            LEFT JOIN property_valuations pv ON pv.property_id = p.id
            LEFT JOIN rental_listings rl ON rl.property_id = p.id
            GROUP BY p.suburb_code, s.name
        """
        return self.query(sql)

    def get_price_distribution(self, suburb_code: str | None = None) -> pd.DataFrame:
        where = "WHERE ps.sale_price IS NOT NULL"
        params = {}
        if suburb_code:
            where += " AND p.suburb_code = :suburb"
            params["suburb"] = suburb_code
        sql = f"""
            SELECT
                p.suburb_code,
                ps.sale_price,
                ps.sale_date,
                p.property_type,
                p.bedrooms,
                p.bathrooms,
                p.erf_size_sq_m,
                p.floor_area_sq_m
            FROM property_sales ps
            JOIN properties p ON ps.property_id = p.id
            {where}
        """
        return self.query(sql, params) if params else self.query(sql)

    def get_crime_trends(self, suburb_code: str | None = None) -> pd.DataFrame:
        where = ""
        params: dict[str, Any] = {}
        if suburb_code:
            where = "WHERE cr.suburb_code = :suburb"
            params["suburb"] = suburb_code
        sql = f"""
            SELECT
                cr.year,
                cr.quarter,
                cr.crime_category,
                cr.police_station,
                SUM(cr.incident_count) AS total_incidents
            FROM crime_records cr
            {where}
            GROUP BY cr.year, cr.quarter, cr.crime_category, cr.police_station
            ORDER BY cr.year DESC, cr.quarter DESC
        """
        return self.query(sql, params) if params else self.query(sql)

    def get_top_suburbs_by_metric(
        self, metric: str = "avg_sale_price", limit: int = 20
    ) -> pd.DataFrame:
        valid_metrics = {
            "avg_sale_price": "AVG(ps.sale_price)",
            "median_sale_price": "MEDIAN(ps.sale_price)",
            "avg_rent": "AVG(rl.monthly_rent)",
            "walk_score": "AVG(s.walk_score)",
            "avg_income": "AVG(s.avg_income)",
            "crime_index": "AVG(s.crime_index)",
            "appreciation": "(AVG(ps.sale_price) - LAG(AVG(ps.sale_price)) OVER (PARTITION BY p.suburb_code ORDER BY EXTRACT(YEAR FROM ps.sale_date))) / LAG(AVG(ps.sale_price)) OVER (PARTITION BY p.suburb_code ORDER BY EXTRACT(YEAR FROM ps.sale_date))",
        }
        agg = valid_metrics.get(metric, "AVG(ps.sale_price)")
        sql = f"""
            SELECT
                s.code,
                s.name AS suburb_name,
                m.name AS municipality,
                {agg} AS value
            FROM suburbs s
            JOIN municipalities m ON m.code = s.municipality_code
            LEFT JOIN properties p ON p.suburb_code = s.code
            LEFT JOIN property_sales ps ON ps.property_id = p.id
            LEFT JOIN rental_listings rl ON rl.property_id = p.id AND rl.is_active
            GROUP BY s.code, s.name, m.name
            ORDER BY value DESC
            LIMIT {limit}
        """
        return self.query(sql)

    def close(self):
        if self._conn:
            self._conn.close()
            self._conn = None
