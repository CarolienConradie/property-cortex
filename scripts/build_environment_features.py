"""
Distance-to-coast and elevation for every property.

The coverage map made the case for these: median municipal value runs from
R125,500 in inland Theewaterskloof to R885,000 in coastal Mossel Bay, a
sevenfold spread across four adjacent Western Cape municipalities. `municipality`
already captures that as a categorical, but a categorical cannot transfer to a
fifth town — a distance can.

Both features come from free sources:
  coastline  OpenStreetMap natural=coastline, via the Overpass API
  elevation  Open-Meteo elevation API (no key, no quota published)

Elevation is sampled per H3 resolution-9 cell (~0.1 km²) rather than per
property: there are 6,755 cells against 96,395 properties, terrain varies
smoothly at that scale, and it turns ~964 API calls into ~68.

    PYTHONPATH=src/backend python scripts/build_environment_features.py
"""

import logging
import sys
import time

import httpx
from app.infrastructure.db.base import SessionLocal
from sqlalchemy import text

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"
ELEVATION_BATCH = 100

# Generous box around all four municipalities, extended south to be sure the
# whole coastline between them is captured.
# One box per country. Coastline is fetched in longitude strips within each.
COAST_BBOXES = {
    "ZA": (-35.2, 18.5, -33.3, 23.0),
    "GB": (49.8, -6.0, 54.2, 0.3),
}


def _fetch_chunk(south: float, west: float, north: float, east: float) -> list[list[tuple]]:
    query = f"""
    [out:json][timeout:120];
    way["natural"="coastline"]({south},{west},{north},{east});
    out geom;
    """
    for url in OVERPASS_MIRRORS:
        try:
            response = httpx.post(url, data={"data": query}, timeout=180.0)
            response.raise_for_status()
            return [
                [(p["lon"], p["lat"]) for p in el["geometry"]]
                for el in response.json().get("elements", [])
                if el.get("geometry") and len(el["geometry"]) > 1
            ]
        except Exception:
            time.sleep(3)
    return []


def fetch_coastline() -> list[list[tuple[float, float]]]:
    """
    Fetch the coastline in longitude strips.

    A single request covering the whole 4.5-degree span is reliably rejected or
    timed out by every Overpass mirror; narrow strips succeed. Ways that cross a
    boundary simply appear in both strips, which costs nothing — the geometry is
    only ever used as a distance target.
    """
    lines: list[list[tuple[float, float]]] = []
    for country, (south, west, north, east) in COAST_BBOXES.items():
        step = 1.0
        lon = west
        while lon < east:
            upper = min(lon + step, east)
            chunk = _fetch_chunk(south, lon, north, upper)
            logger.info("  %s %.1f-%.1f E: %d ways", country, lon, upper, len(chunk))
            lines.extend(chunk)
            lon = upper
            time.sleep(1)
    if not lines:
        raise RuntimeError("could not fetch coastline from any Overpass mirror")
    return lines


def build_coast_distance(db) -> None:
    logger.info("fetching OSM coastline...")
    lines = fetch_coastline()
    logger.info("  %d coastline ways", len(lines))

    wkt = (
        "MULTILINESTRING("
        + ",".join("(" + ",".join(f"{lon} {lat}" for lon, lat in line) + ")" for line in lines)
        + ")"
    )

    db.execute(text("DROP TABLE IF EXISTS coastline"))
    db.execute(text("CREATE TABLE coastline (geom geometry(MultiLineString, 4326))"))
    db.execute(
        text("INSERT INTO coastline (geom) VALUES (ST_GeomFromText(:wkt, 4326))"), {"wkt": wkt}
    )
    db.execute(text("CREATE INDEX idx_coastline_geom ON coastline USING gist(geom)"))
    db.commit()

    logger.info("computing distance to coast for every property...")
    started = time.time()
    db.execute(
        text(
            """
            UPDATE property_environment_features ef
            SET dist_coast_m = sub.d
            FROM (
                SELECT p.id, ST_Distance(p.location::geography, c.geom::geography) AS d
                FROM properties p CROSS JOIN coastline c
            ) sub
            WHERE ef.property_id = sub.id
            """
        )
    )
    db.commit()
    logger.info("  done in %.0fs", time.time() - started)


def build_elevation(db) -> None:
    # Resumable: Open-Meteo rate-limits at this volume, so cells already resolved
    # on a previous run are skipped rather than re-fetched.
    db.execute(
        text(
            "CREATE TABLE IF NOT EXISTS h3_elevation (h3_9 VARCHAR(20) PRIMARY KEY, elevation_m FLOAT)"
        )
    )
    db.commit()
    cells = db.execute(
        text(
            """
            SELECT p.h3_9,
                   avg(p.latitude)::float AS lat,
                   avg(p.longitude)::float AS lon
            FROM properties p
            LEFT JOIN h3_elevation e ON e.h3_9 = p.h3_9
            WHERE p.h3_9 IS NOT NULL AND e.h3_9 IS NULL
            GROUP BY p.h3_9
            """
        )
    ).all()
    logger.info("sampling elevation for %d unresolved H3-9 cells...", len(cells))

    elevations: dict[str, float] = {}
    client = httpx.Client(timeout=60.0)
    for start in range(0, len(cells), ELEVATION_BATCH):
        chunk = cells[start : start + ELEVATION_BATCH]
        params = {
            "latitude": ",".join(f"{c.lat:.5f}" for c in chunk),
            "longitude": ",".join(f"{c.lon:.5f}" for c in chunk),
        }
        for attempt in range(5):
            try:
                response = client.get(ELEVATION_URL, params=params)
                response.raise_for_status()
                for cell, value in zip(chunk, response.json()["elevation"], strict=True):
                    elevations[cell.h3_9] = float(value)
                break
            except Exception as exc:
                if attempt == 4:
                    logger.warning("  batch at %d failed: %s", start, str(exc)[:80])
                # Exponential backoff; 429 is the common failure at this volume.
                time.sleep(5 * (2**attempt))
        # Deliberate pacing. Open-Meteo publishes no hard quota but throttles
        # aggressively, and a partial elevation layer is worse than a slow one.
        time.sleep(1.5)
        if start and start % 1000 == 0:
            logger.info("  %d / %d", start, len(cells))

    logger.info("  resolved %d / %d cells", len(elevations), len(cells))

    if elevations:
        db.execute(
            text(
                "INSERT INTO h3_elevation (h3_9, elevation_m) VALUES (:h, :e) "
                "ON CONFLICT (h3_9) DO UPDATE SET elevation_m = EXCLUDED.elevation_m"
            ),
            [{"h": h, "e": e} for h, e in elevations.items()],
        )
        db.commit()
    total = db.execute(text("SELECT count(*) FROM h3_elevation")).scalar()
    logger.info("  h3_elevation now holds %d cells", total)

    # Terrain roughness: how much elevation varies among neighbouring cells of
    # the same H3-8 parent. Flat coastal plain and steep mountainside score very
    # differently, and steepness constrains what can be built.
    db.execute(
        text(
            """
            UPDATE property_environment_features ef
            SET elevation_m = e.elevation_m,
                terrain_roughness_m = r.roughness
            FROM properties p
            JOIN h3_elevation e ON e.h3_9 = p.h3_9
            LEFT JOIN (
                SELECT p2.h3_8, stddev_pop(e2.elevation_m) AS roughness
                FROM properties p2
                JOIN h3_elevation e2 ON e2.h3_9 = p2.h3_9
                GROUP BY p2.h3_8
            ) r ON r.h3_8 = p.h3_8
            WHERE ef.property_id = p.id
            """
        )
    )
    db.commit()


def main() -> None:
    db = SessionLocal()
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS property_environment_features (
                property_id UUID PRIMARY KEY REFERENCES properties(id) ON DELETE CASCADE,
                dist_coast_m DOUBLE PRECISION,
                elevation_m DOUBLE PRECISION,
                terrain_roughness_m DOUBLE PRECISION,
                built_at TIMESTAMP DEFAULT now()
            )
            """
        )
    )
    # Rebuilding the row set would discard the coast distances already computed,
    # so --elevation-only resumes into the existing table instead.
    if "--elevation-only" not in sys.argv:
        db.execute(text("TRUNCATE property_environment_features"))
        db.execute(
            text(
                "INSERT INTO property_environment_features (property_id) SELECT id FROM properties"
            )
        )
    db.commit()

    if "--elevation-only" not in sys.argv:
        build_coast_distance(db)
    build_elevation(db)

    summary = (
        db.execute(
            text(
                """
                SELECT replace(v.source, 'valuation_roll_', '') AS municipality,
                       count(*) AS n,
                       round(avg(ef.dist_coast_m)) AS avg_coast_m,
                       round(min(ef.dist_coast_m)) AS min_coast_m,
                       round(avg(ef.elevation_m)) AS avg_elev_m,
                       round(avg(ef.terrain_roughness_m)::numeric, 1) AS avg_roughness,
                       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY v.market_value))
                           AS median_value
                FROM property_environment_features ef
                JOIN properties p ON p.id = ef.property_id
                JOIN property_valuations v ON v.property_id = p.id
                WHERE v.source LIKE 'valuation_roll_%'
                GROUP BY 1
                ORDER BY median_value DESC
                """
            )
        )
        .mappings()
        .all()
    )

    logger.info(
        "\n%-16s %8s %12s %10s %10s %12s",
        "municipality",
        "n",
        "avg coast",
        "min",
        "elev",
        "median R",
    )
    for r in summary:
        logger.info(
            "%-16s %8d %10.0f m %8.0f m %8.0f m %12.0f",
            r["municipality"],
            r["n"],
            r["avg_coast_m"] or 0,
            r["min_coast_m"] or 0,
            r["avg_elev_m"] or 0,
            r["median_value"],
        )


if __name__ == "__main__":
    main()
