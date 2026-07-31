import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


class FeatureEngine:
    """
    Compute derived geospatial and neighbourhood features.

    Takes raw property data and enriches it with computed features:
    - Distances to amenities (CBD, schools, hospitals, beaches, etc.)
    - Neighbourhood statistics (crime density, amenity density, etc.)
    - Walkability and transit scores
    - H3 spatial context features
    """

    def __init__(self, db: Session):
        self.db = db

    def compute_property_features(self, property_id: str) -> dict[str, Any]:
        return {
            **self._compute_distance_features(property_id),
            **self._compute_neighbourhood_features(property_id),
            **self._compute_market_context(property_id),
        }

    def _compute_distance_features(self, property_id: str) -> dict[str, Any]:
        sql = text(
            """
        WITH prop AS (
            SELECT location, suburb_code
            FROM properties WHERE id = :pid
        )
        SELECT
            (SELECT MIN(ST_Distance(p.location::geography, a.location::geography)::numeric)
             FROM amenities a, prop p
             WHERE a.amenity_type IN ('school', 'university')) AS distance_nearest_school,

            (SELECT MIN(ST_Distance(p.location::geography, a.location::geography)::numeric)
             FROM amenities a, prop p
             WHERE a.category = 'healthcare') AS distance_nearest_hospital,

            (SELECT MIN(ST_Distance(p.location::geography, a.location::geography)::numeric)
             FROM amenities a, prop p
             WHERE a.category = 'food_drink') AS distance_nearest_restaurant,

            (SELECT MIN(ST_Distance(p.location::geography, a.location::geography)::numeric)
             FROM amenities a, prop p
             WHERE a.amenity_type IN ('supermarket', 'convenience')) AS distance_nearest_supermarket,

            (SELECT MIN(ST_Distance(p.location::geography, a.location::geography)::numeric)
             FROM amenities a, prop p
             WHERE a.amenity_type = 'bank') AS distance_nearest_bank,

            (SELECT MIN(ST_Distance(p.location::geography, a.location::geography)::numeric)
             FROM amenities a, prop p
             WHERE a.amenity_type IN ('gym', 'fitness_centre')) AS distance_nearest_gym,

            (SELECT MIN(ST_Distance(p.location::geography, a.location::geography)::numeric)
             FROM amenities a, prop p
             WHERE a.category = 'beach') AS distance_nearest_beach,

            (SELECT MIN(ST_Distance(p.location::geography, pts.location::geography)::numeric)
             FROM public_transport_stops pts, prop p) AS distance_nearest_transit,

            (SELECT COUNT(*)::integer
             FROM amenities a, prop p
             WHERE ST_DWithin(p.location::geography, a.location::geography, 1000)
             AND a.amenity_type IN ('school', 'university')) AS school_count_1km,

            (SELECT COUNT(*)::integer
             FROM amenities a, prop p
             WHERE ST_DWithin(p.location::geography, a.location::geography, 1000)
             AND a.category = 'food_drink') AS restaurant_count_1km,

            (SELECT COUNT(*)::integer
             FROM amenities a, prop p
             WHERE ST_DWithin(p.location::geography, a.location::geography, 500)) AS amenity_count_500m
        """
        )
        row = self.db.execute(sql, {"pid": property_id}).fetchone()
        if not row:
            return {}
        return {
            "distance_nearest_school_m": float(row[0]) if row[0] else None,
            "distance_nearest_hospital_m": float(row[1]) if row[1] else None,
            "distance_nearest_restaurant_m": float(row[2]) if row[2] else None,
            "distance_nearest_supermarket_m": float(row[3]) if row[3] else None,
            "distance_nearest_bank_m": float(row[4]) if row[4] else None,
            "distance_nearest_gym_m": float(row[5]) if row[5] else None,
            "distance_nearest_beach_m": float(row[6]) if row[6] else None,
            "distance_nearest_transit_m": float(row[7]) if row[7] else None,
            "school_count_1km": int(row[8]) if row[8] else 0,
            "restaurant_count_1km": int(row[9]) if row[9] else 0,
            "amenity_count_500m": int(row[10]) if row[10] else 0,
        }

    def _compute_neighbourhood_features(self, property_id: str) -> dict[str, Any]:
        sql = text(
            """
        WITH prop AS (
            SELECT suburb_code, h3_8, h3_9, h3_10 FROM properties WHERE id = :pid
        )
        SELECT
            (SELECT AVG(ps.sale_price)::numeric
             FROM property_sales ps
             JOIN properties p ON ps.property_id = p.id
             JOIN prop ON p.suburb_code = prop.suburb_code
             WHERE ps.sale_date >= NOW() - INTERVAL '2 years'
            ) AS suburb_avg_price_2yr,

            (SELECT AVG(ps.sale_price)::numeric
             FROM property_sales ps
             JOIN properties p ON ps.property_id = p.id
             WHERE p.h3_8 = (SELECT h3_8 FROM prop)
             AND ps.sale_date >= NOW() - INTERVAL '2 years'
            ) AS h3_avg_price_2yr,

            (SELECT AVG(rl.monthly_rent)::numeric
             FROM rental_listings rl
             JOIN properties p ON rl.property_id = p.id
             JOIN prop ON p.suburb_code = prop.suburb_code
             WHERE rl.is_active = true
            ) AS suburb_avg_rent,

            (SELECT COUNT(*)::integer
             FROM crime_records cr
             WHERE cr.suburb_code = (SELECT suburb_code FROM prop)
             AND cr.year >= EXTRACT(YEAR FROM NOW()) - 1
            ) AS crime_count_1yr,

            (SELECT COUNT(*)::integer
             FROM amenities a
             JOIN prop ON a.suburb_code = prop.suburb_code
            ) AS amenity_density
        """
        )
        row = self.db.execute(sql, {"pid": property_id}).fetchone()
        if not row:
            return {}
        return {
            "suburb_avg_price_2yr": float(row[0]) if row[0] else None,
            "h3_avg_price_2yr": float(row[1]) if row[1] else None,
            "suburb_avg_rent": float(row[2]) if row[2] else None,
            "crime_count_1yr": int(row[3]) if row[3] else 0,
            "amenity_density": int(row[4]) if row[4] else 0,
        }

    def _compute_market_context(self, property_id: str) -> dict[str, Any]:
        sql = text(
            """
        WITH prop AS (
            SELECT suburb_code FROM properties WHERE id = :pid
        )
        SELECT
            (SELECT AVG(value)::numeric
             FROM economic_indicators
             WHERE indicator_code = 'repo_rate'
             AND date >= NOW() - INTERVAL '3 months'
            ) AS avg_repo_rate_3m,

            (SELECT AVG(value)::numeric
             FROM economic_indicators
             WHERE indicator_code = 'cpi_headline'
             AND date >= NOW() - INTERVAL '12 months'
            ) AS avg_cpi_12m
        """
        )
        row = self.db.execute(sql, {"pid": property_id}).fetchone()
        return {
            "avg_repo_rate_3m": float(row[0]) if row and row[0] else None,
            "avg_cpi_12m": float(row[1]) if row and row[1] else None,
        }

    def compute_suburb_features(self, suburb_code: str) -> dict[str, Any]:
        sql = text(
            """
        SELECT
            s.population,
            s.avg_income,
            COUNT(DISTINCT a.id) AS amenity_count,
            COUNT(DISTINCT pt.id) AS transit_count,
            COUNT(DISTINCT cr.id) AS crime_count_total,
            AVG(p.erf_size_sq_m)::numeric AS avg_erf_size,
            AVG(p.floor_area_sq_m)::numeric AS avg_floor_area
        FROM suburbs s
        LEFT JOIN properties p ON p.suburb_code = s.code
        LEFT JOIN amenities a ON a.suburb_code = s.code
        LEFT JOIN public_transport_stops pt ON pt.suburb_code = s.code
        LEFT JOIN crime_records cr ON cr.suburb_code = s.code
        WHERE s.code = :sc
        GROUP BY s.code, s.population, s.avg_income
        """
        )
        row = self.db.execute(sql, {"sc": suburb_code}).fetchone()
        if not row:
            return {}
        return {
            "population": int(row[0]) if row[0] else None,
            "avg_income": float(row[1]) if row[1] else None,
            "amenity_count": int(row[2]) if row[2] else 0,
            "transit_count": int(row[3]) if row[3] else 0,
            "crime_count_total": int(row[4]) if row[4] else 0,
            "avg_erf_size_sq_m": float(row[5]) if row[5] else None,
            "avg_floor_area_sq_m": float(row[6]) if row[6] else None,
        }

    def update_suburb_scores(self) -> int:
        logger.info("Updating suburb walkability and transit scores...")
        sql = text(
            """
        UPDATE suburbs s
        SET
            walk_score = LEAST(100, ROUND(100 * (1 - exp(-1.0 * (
                (SELECT COUNT(*)
                 FROM amenities a
                 WHERE a.suburb_code = s.code
                   AND a.amenity_type IN ('supermarket', 'convenience', 'pharmacy', 'school')) * 5
                + (SELECT COUNT(*)
                   FROM amenities a
                   WHERE a.suburb_code = s.code
                     AND a.category = 'food_drink') * 3
                + (SELECT COUNT(*)
                   FROM public_transport_stops pt
                   WHERE pt.suburb_code = s.code) * 3
                + LEAST(20, COALESCE(s.population, 0) / 1000)
            ) / 600)))),
            transit_score = LEAST(100, ROUND(
                (SELECT COUNT(*)
                 FROM public_transport_stops pt
                 WHERE pt.suburb_code = s.code) * 100.0 / 80
            ))
        """
        )
        self.db.execute(sql)
        self.db.commit()
        count = self.db.execute(
            text("SELECT COUNT(*) FROM suburbs WHERE walk_score IS NOT NULL")
        ).scalar()
        logger.info(f"Updated scores for {count} suburbs")
        return count or 0
