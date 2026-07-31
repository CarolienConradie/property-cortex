import logging
from pathlib import Path

import polars as pl
from app.infrastructure.geo.features import FeatureEngine
from app.infrastructure.pipelines.base import BasePipeline
from sqlalchemy import text

logger = logging.getLogger(__name__)


class FeatureEngineeringPipeline(BasePipeline):
    """
    Compute derived features for all properties and store in feature store.

    Runs the FeatureEngine for every property to compute:
    - Distance to amenities (schools, hospitals, shops, transit, beaches)
    - Neighbourhood context (crime density, amenity density)
    - Market context (average prices, rental rates)
    - Economic indicators (repo rate, CPI)

    Output is written to the feature store (PostgreSQL + Parquet) for
    use by ML training pipelines.
    """

    quality_suites = ["feature_store"]

    def __init__(self, db):
        super().__init__(db)
        self.engine = FeatureEngine(db)
        self.feature_store_path = Path("data/feature_store")

    def extract(self) -> pl.DataFrame:
        logger.info("Extracting all property IDs for feature computation...")
        result = self.db.execute(
            text(
                """
            SELECT id, sg_code_21, suburb_code, h3_8
            FROM properties
            ORDER BY id
        """
            )
        ).fetchall()
        df = pl.DataFrame(
            {
                "property_id": [str(r[0]) for r in result],
                "sg_code_21": [r[1] for r in result],
                "suburb_code": [r[2] for r in result],
                "h3_8": [r[3] for r in result],
            }
        )
        logger.info(f"Found {df.height} properties for feature computation")
        return df

    def transform(self, properties: pl.DataFrame) -> pl.DataFrame:
        logger.info("Computing features for all properties...")
        all_features = []
        batch_size = 100
        total = properties.height

        for i in range(0, total, batch_size):
            batch = properties.slice(i, batch_size)
            for row in batch.iter_rows(named=True):
                try:
                    features = self.engine.compute_property_features(row["property_id"])
                    features["property_id"] = row["property_id"]
                    features["suburb_code"] = row["suburb_code"]
                    features["h3_8"] = row["h3_8"]
                    all_features.append(features)
                except Exception as e:
                    logger.debug(f"Failed features for {row['property_id']}: {e}")

            if (i + batch_size) % 500 == 0 or (i + batch_size) >= total:
                logger.info(f"  Features computed: {min(i + batch_size, total)}/{total}")

        df = pl.DataFrame(all_features)
        logger.info(f"Computed {len(df.columns)} features for {df.height} properties")
        return df

    def load(self, df: pl.DataFrame) -> int:
        if df.height == 0:
            return 0

        self.feature_store_path.mkdir(parents=True, exist_ok=True)

        parquet_path = self.feature_store_path / "property_features.parquet"
        df.write_parquet(str(parquet_path))
        logger.info(f"Feature store written to {parquet_path}")

        csv_path = self.feature_store_path / "property_features.csv"
        df.write_csv(str(csv_path))
        logger.info(f"Feature store CSV written to {csv_path}")

        feature_sql = text(
            """
        CREATE TABLE IF NOT EXISTS feature_store (
            property_id UUID PRIMARY KEY REFERENCES properties(id),
            suburb_code VARCHAR(20),
            h3_8 VARCHAR(20),
            distance_nearest_school_m FLOAT,
            distance_nearest_hospital_m FLOAT,
            distance_nearest_restaurant_m FLOAT,
            distance_nearest_supermarket_m FLOAT,
            distance_nearest_bank_m FLOAT,
            distance_nearest_gym_m FLOAT,
            distance_nearest_beach_m FLOAT,
            distance_nearest_transit_m FLOAT,
            school_count_1km INTEGER,
            restaurant_count_1km INTEGER,
            amenity_count_500m INTEGER,
            suburb_avg_price_2yr FLOAT,
            h3_avg_price_2yr FLOAT,
            suburb_avg_rent FLOAT,
            crime_count_1yr INTEGER,
            amenity_density INTEGER,
            avg_repo_rate_3m FLOAT,
            avg_cpi_12m FLOAT,
            computed_at TIMESTAMP DEFAULT NOW()
        )
        """
        )
        self.db.execute(feature_sql)

        upsert_sql = text(
            """
        INSERT INTO feature_store (
            property_id, suburb_code, h3_8,
            distance_nearest_school_m, distance_nearest_hospital_m,
            distance_nearest_restaurant_m, distance_nearest_supermarket_m,
            distance_nearest_bank_m, distance_nearest_gym_m,
            distance_nearest_beach_m, distance_nearest_transit_m,
            school_count_1km, restaurant_count_1km, amenity_count_500m,
            suburb_avg_price_2yr, h3_avg_price_2yr, suburb_avg_rent,
            crime_count_1yr, amenity_density,
            avg_repo_rate_3m, avg_cpi_12m
        ) VALUES (
            :property_id, :suburb_code, :h3_8,
            :distance_nearest_school_m, :distance_nearest_hospital_m,
            :distance_nearest_restaurant_m, :distance_nearest_supermarket_m,
            :distance_nearest_bank_m, :distance_nearest_gym_m,
            :distance_nearest_beach_m, :distance_nearest_transit_m,
            :school_count_1km, :restaurant_count_1km, :amenity_count_500m,
            :suburb_avg_price_2yr, :h3_avg_price_2yr, :suburb_avg_rent,
            :crime_count_1yr, :amenity_density,
            :avg_repo_rate_3m, :avg_cpi_12m
        ) ON CONFLICT (property_id) DO UPDATE SET
            suburb_code = EXCLUDED.suburb_code,
            h3_8 = EXCLUDED.h3_8,
            distance_nearest_school_m = EXCLUDED.distance_nearest_school_m,
            distance_nearest_hospital_m = EXCLUDED.distance_nearest_hospital_m,
            distance_nearest_restaurant_m = EXCLUDED.distance_nearest_restaurant_m,
            distance_nearest_supermarket_m = EXCLUDED.distance_nearest_supermarket_m,
            distance_nearest_bank_m = EXCLUDED.distance_nearest_bank_m,
            distance_nearest_gym_m = EXCLUDED.distance_nearest_gym_m,
            distance_nearest_beach_m = EXCLUDED.distance_nearest_beach_m,
            distance_nearest_transit_m = EXCLUDED.distance_nearest_transit_m,
            school_count_1km = EXCLUDED.school_count_1km,
            restaurant_count_1km = EXCLUDED.restaurant_count_1km,
            amenity_count_500m = EXCLUDED.amenity_count_500m,
            suburb_avg_price_2yr = EXCLUDED.suburb_avg_price_2yr,
            h3_avg_price_2yr = EXCLUDED.h3_avg_price_2yr,
            suburb_avg_rent = EXCLUDED.suburb_avg_rent,
            crime_count_1yr = EXCLUDED.crime_count_1yr,
            amenity_density = EXCLUDED.amenity_density,
            avg_repo_rate_3m = EXCLUDED.avg_repo_rate_3m,
            avg_cpi_12m = EXCLUDED.avg_cpi_12m,
            computed_at = NOW()
        """
        )

        count = 0
        for row in df.iter_rows(named=True):
            try:
                self.db.execute(upsert_sql, row)
                count += 1
            except Exception as e:
                logger.debug(f"Failed to upsert {row.get('property_id')}: {e}")

            if count % 200 == 0:
                self.db.commit()

        self.db.commit()
        logger.info(f"Loaded {count} feature records into feature_store")
        return count


class SuburbFeaturePipeline(BasePipeline):
    """Update aggregated suburb-level features and scores."""

    def __init__(self, db):
        super().__init__(db)
        self.engine = FeatureEngine(db)

    def extract(self) -> list[str]:
        result = self.db.execute(text("SELECT code FROM suburbs")).fetchall()
        return [r[0] for r in result]

    def transform(self, suburb_codes: list[str]) -> pl.DataFrame:
        rows = []
        for code in suburb_codes:
            try:
                features = self.engine.compute_suburb_features(code)
                features["suburb_code"] = code
                rows.append(features)
            except Exception as e:
                logger.debug(f"Failed suburb features for {code}: {e}")
        return pl.DataFrame(rows)

    def load(self, df: pl.DataFrame) -> int:
        self.engine.update_suburb_scores()
        return df.height
