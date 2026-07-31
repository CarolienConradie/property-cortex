import logging
import os
import subprocess
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.infrastructure.pipelines.base import BasePipeline
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

OSM_TABLES = [
    "amenities",
    "roads",
    "public_transport_stops",
    "buildings",
    "landuse",
    "water",
    "natural",
]

OSM_SUBURB_POLYGONS = {
    "CPT-CBD": "City Centre",
    "CPT-GBA": "Green Point",
    "CPT-WTC": "V&A Waterfront",
    "CPT-SEA": "Sea Point",
    "CPT-CSN": "Camps Bay",
    "CPT-RND": "Rondebosch",
    "CPT-NWT": "Newlands",
    "CPT-CRH": "Claremont",
}


class OSMImportPipeline(BasePipeline):
    quality_suites = ["osm"]
    """
    Import OpenStreetMap data for South Africa.

    Downloads the latest PBF extract from Geofabrik and imports it into
    PostgreSQL/PostGIS using osm2pgsql, then processes into our schema.

    The OSM data provides: roads, amenities, buildings, landuse,
    public transport, water bodies, and natural features.
    """

    def __init__(self, db: Session):
        super().__init__(db)
        self.pbf_path = Path(settings.osm_pbf_path)
        self.pbf_path.parent.mkdir(parents=True, exist_ok=True)

    def extract(self) -> Path:
        if self.pbf_path.exists():
            logger.info(f"OSM PBF already exists at {self.pbf_path}")
            return self.pbf_path

        logger.info(f"Downloading OSM data from {settings.geofabrik_url}...")
        result = subprocess.run(
            ["curl", "-L", "-o", str(self.pbf_path), settings.geofabrik_url],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(f"Failed to download OSM data: {result.stderr}")
        logger.info(f"Downloaded OSM PBF ({self.pbf_path.stat().st_size / 1e6:.1f} MB)")
        return self.pbf_path

    def transform(self, pbf_path: Path) -> Path:
        logger.info("OSM data already in PBF format — no transformation needed")
        return pbf_path

    def _ensure_extensions(self):
        self.db.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
        self.db.execute(text("CREATE EXTENSION IF NOT EXISTS hstore;"))
        self.db.execute(text("CREATE EXTENSION IF NOT EXISTS h3;"))
        self.db.commit()

    def _import_osm2pgsql(self, pbf_path: Path):
        logger.info("Running osm2pgsql import...")
        cmd = [
            "osm2pgsql",
            "--create",
            "--slim",
            "--hstore",
            "--extra-attributes",
            "--latlong",
            "--host",
            "localhost",
            "--port",
            "5432",
            "--database",
            "property_cortex",
            "--username",
            "property_cortex",
            str(pbf_path),
        ]
        env = {**os.environ, "PGPASSWORD": "property_cortex"}
        result = subprocess.run(cmd, capture_output=True, text=True, env=env)
        if result.returncode != 0:
            raise RuntimeError(f"osm2pgsql failed: {result.stderr}")
        logger.info("osm2pgsql import complete")

    def _process_amenities(self):
        logger.info("Processing amenities from OSM...")
        query = """
        INSERT INTO amenities (osm_id, amenity_type, name, latitude, longitude, location, category)
        SELECT
            osm_id,
            COALESCE(shop, amenity, leisure, tourism, "natural") AS amenity_type,
            name,
            ST_Y(way) AS latitude,
            ST_X(way) AS longitude,
            way AS location,
            CASE
                WHEN shop IS NOT NULL THEN 'shop'
                WHEN amenity IN ('school', 'university', 'college') THEN 'education'
                WHEN amenity IN ('hospital', 'clinic', 'pharmacy', 'doctors') THEN 'healthcare'
                WHEN amenity IN ('restaurant', 'cafe', 'fast_food', 'pub') THEN 'food_drink'
                WHEN amenity IN ('bank', 'atm') THEN 'financial'
                WHEN amenity IN ('fuel', 'car_wash', 'car_repair') THEN 'automotive'
                WHEN leisure IS NOT NULL THEN 'leisure'
                WHEN tourism = 'hotel' THEN 'accommodation'
                WHEN "natural" = 'beach' THEN 'beach'
                ELSE 'other'
            END AS category
        FROM planet_osm_point
        WHERE
            shop IS NOT NULL
            OR amenity IS NOT NULL
            OR leisure IS NOT NULL
            OR tourism IS NOT NULL
            OR "natural" = 'beach'
        ON CONFLICT (osm_id) DO NOTHING;
        """
        self.db.execute(text(query))
        self.db.commit()
        count = self.db.execute(text("SELECT COUNT(*) FROM amenities")).scalar()
        logger.info(f"Imported {count} amenities")

    def _process_roads(self):
        logger.info("Processing roads from OSM...")
        query = """
        INSERT INTO roads (osm_id, name, road_type, geometry, surface, speed_limit)
        SELECT
            osm_id,
            name,
            COALESCE(highway, railway) AS road_type,
            way AS geometry,
            surface,
            NULLIF(regexp_replace(tags->'maxspeed', '[^0-9]', '', 'g'), '')::integer AS speed_limit
        FROM planet_osm_line
        WHERE highway IS NOT NULL OR railway IS NOT NULL
        ON CONFLICT (osm_id) DO NOTHING;
        """
        self.db.execute(text(query))
        self.db.commit()
        count = self.db.execute(text("SELECT COUNT(*) FROM roads")).scalar()
        logger.info(f"Imported {count} roads")

    def _process_transport_stops(self):
        logger.info("Processing public transport stops...")
        query = """
        INSERT INTO public_transport_stops (osm_id, name, stop_type, latitude, longitude, location)
        SELECT
            osm_id,
            name,
            COALESCE(public_transport, railway, amenity) AS stop_type,
            ST_Y(way) AS latitude,
            ST_X(way) AS longitude,
            way AS location
        FROM planet_osm_point
        WHERE
            public_transport IN ('stop_position', 'platform', 'station')
            OR railway IN ('station', 'halt', 'tram_stop', 'subway_entrance')
            OR amenity = 'bus_station'
        ON CONFLICT (osm_id) DO NOTHING;
        """
        self.db.execute(text(query))
        self.db.commit()
        count = self.db.execute(text("SELECT COUNT(*) FROM public_transport_stops")).scalar()
        logger.info(f"Imported {count} transport stops")

    def _update_h3_indexes(self):
        logger.info("Updating H3 indexes for amenities...")
        self.db.execute(
            text(
                """
            UPDATE amenities
            SET h3_8 = h3_lat_lng_to_cell(point(longitude::float8, latitude::float8), 8)::text
            WHERE h3_8 IS NULL;
        """
            )
        )
        self.db.commit()
        logger.info("H3 indexes updated")

    def _match_suburbs(self):
        logger.info("Matching amenities and transport stops to suburbs by nearest centroid...")
        self.db.execute(
            text(
                """
            WITH matched AS (
                SELECT DISTINCT ON (a.id) a.id AS aid, s.code
                FROM amenities a
                CROSS JOIN LATERAL (
                    SELECT s.code
                    FROM suburbs s
                    WHERE s.latitude IS NOT NULL
                      AND ST_Distance(
                          a.location::geography,
                          ST_SetSRID(ST_MakePoint(s.longitude, s.latitude), 4326)::geography
                      ) <= 2000
                    ORDER BY ST_Distance(
                        a.location::geography,
                        ST_SetSRID(ST_MakePoint(s.longitude, s.latitude), 4326)::geography
                    )
                    LIMIT 1
                ) s
                WHERE a.suburb_code IS NULL
            )
            UPDATE amenities a
            SET suburb_code = m.code
            FROM matched m
            WHERE a.id = m.aid;
        """
            )
        )
        self.db.execute(
            text(
                """
            WITH matched AS (
                SELECT DISTINCT ON (pt.id) pt.id AS pid, s.code
                FROM public_transport_stops pt
                CROSS JOIN LATERAL (
                    SELECT s.code
                    FROM suburbs s
                    WHERE s.latitude IS NOT NULL
                      AND ST_Distance(
                          pt.location::geography,
                          ST_SetSRID(ST_MakePoint(s.longitude, s.latitude), 4326)::geography
                      ) <= 2000
                    ORDER BY ST_Distance(
                        pt.location::geography,
                        ST_SetSRID(ST_MakePoint(s.longitude, s.latitude), 4326)::geography
                    )
                    LIMIT 1
                ) s
                WHERE pt.suburb_code IS NULL
            )
            UPDATE public_transport_stops pt
            SET suburb_code = m.code
            FROM matched m
            WHERE pt.id = m.pid;
        """
            )
        )
        self.db.commit()
        logger.info("Suburb matching complete")

    def _populate_suburb_geometries(self):
        logger.info("Populating suburb geometries from OSM place polygons...")
        for code, name in OSM_SUBURB_POLYGONS.items():
            self.db.execute(
                text(
                    """
                UPDATE suburbs s
                SET geometry = ST_Multi(p.way)
                FROM (
                    SELECT way
                    FROM planet_osm_polygon
                    WHERE name = :name AND place = 'suburb'
                    ORDER BY ST_Area(way::geography) ASC
                    LIMIT 1
                ) p
                WHERE s.code = :code
                  AND s.latitude IS NOT NULL
                  AND ST_DWithin(
                      ST_SetSRID(ST_MakePoint(s.longitude, s.latitude), 4326)::geography,
                      ST_Centroid(p.way)::geography,
                      2000
                  );
            """
                ),
                {"name": name, "code": code},
            )
        self.db.execute(
            text(
                """
            UPDATE suburbs s
            SET geometry = ST_Multi(
                ST_Buffer(
                    ST_SetSRID(ST_MakePoint(s.longitude, s.latitude), 4326)::geography,
                    1500
                )::geometry
            )
            WHERE s.latitude IS NOT NULL AND s.geometry IS NULL;
        """
            )
        )
        self.db.commit()
        matched = self.db.execute(
            text("SELECT COUNT(*) FROM suburbs WHERE geometry IS NOT NULL")
        ).scalar()
        logger.info(f"Populated geometries for {matched} suburbs")

    def load(self, pbf_path: Path) -> int:
        self._ensure_extensions()
        self._process_amenities()
        self._process_roads()
        self._process_transport_stops()
        self._update_h3_indexes()
        self._match_suburbs()
        self._populate_suburb_geometries()
        total = self.db.execute(
            text("SELECT COUNT(*) + (SELECT COUNT(*) FROM roads) FROM amenities")
        ).scalar()
        return total or 0


class OSMUpdatePipeline(BasePipeline):
    """
    Incremental update pipeline for OSM data.

    Downloads and applies daily OSM change files (.osc.gz).
    """

    def extract(self) -> Any:
        logger.info("Checking for OSM updates...")
        url = "https://download.geofabrik.de/africa/south-africa-updates/"
        return url

    def transform(self, data: Any) -> Any:
        return data

    def load(self, data: Any) -> int:
        logger.info("OSM update load skipped — manual run recommended")
        return 0
