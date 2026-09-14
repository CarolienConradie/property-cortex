"""
Load Google Open Buildings v3 footprints for the South African roll municipalities.

    PYTHONPATH=src/backend python scripts/load_open_buildings.py

One S2 level-4 tile, 1dd, covers all four municipalities; it is 0.32 GB compressed
and holds 3.29m detections across the south-western Cape. Only those within the
municipalities' extents (plus a 1 km margin) are loaded — the rest of the tile is
Cape Town and farmland the roll data does not reach.

Licence: dual CC BY 4.0 / ODbL v1.0. Attribution is recorded in
docs/datasets/open-buildings.md.

Confidence is loaded as-is (the published floor is 0.65) rather than filtered here.
In this tile the published 90%-precision threshold keeps 1,145 buildings, so which
threshold to use is a modelling decision made by build_building_features.py, and a
load that pre-filtered would force a re-download to change it.
"""

from __future__ import annotations

import csv
import gzip
import io
import logging
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "backend"))

from app.infrastructure.db.base import SessionLocal  # noqa: E402
from sqlalchemy import text  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

TILE = "1dd"
URL = f"https://storage.googleapis.com/open-buildings-data/v3/polygons_s2_level_4_gzip/{TILE}_buildings.csv.gz"
RAW = Path("data/raw/open_buildings") / f"{TILE}_buildings.csv.gz"
MARGIN_DEG = 0.01  # ~1 km, so a building on a municipal edge is not cut off
BATCH = 20_000

# csv's default field limit is 131 kB; a detailed MULTIPOLYGON can exceed it.
csv.field_size_limit(10**8)


def download() -> None:
    if RAW.exists():
        logger.info("using existing %s (%.2f GB)", RAW, RAW.stat().st_size / 1e9)
        return
    RAW.parent.mkdir(parents=True, exist_ok=True)
    partial = RAW.with_suffix(".part")
    logger.info("downloading %s", URL)
    with httpx.stream("GET", URL, timeout=120, follow_redirects=True) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("content-length", 0))
        done = 0
        with partial.open("wb") as out:
            for chunk in resp.iter_bytes(1 << 20):
                out.write(chunk)
                done += len(chunk)
                if total and done % (50 << 20) < (1 << 20):
                    logger.info("  %.0f%%", 100 * done / total)
    # Renamed only once complete, so an interrupted download is never mistaken
    # for a finished one on the next run.
    partial.rename(RAW)


def municipality_boxes(db) -> list[tuple[float, float, float, float]]:
    rows = db.execute(
        text(
            """
            SELECT min(p.longitude), min(p.latitude), max(p.longitude), max(p.latitude)
            FROM properties p JOIN property_valuations v ON v.property_id = p.id
            WHERE starts_with(v.source, 'valuation_roll_')
            GROUP BY v.source
            """
        )
    ).all()
    return [
        (float(a) - MARGIN_DEG, float(b) - MARGIN_DEG, float(c) + MARGIN_DEG, float(d) + MARGIN_DEG)
        for a, b, c, d in rows
    ]


def load() -> None:
    db = SessionLocal()
    db.execute(text("SET statement_timeout = 0"))
    boxes = municipality_boxes(db)
    logger.info("keeping buildings inside %d municipal extents", len(boxes))

    def wanted(lon: float, lat: float) -> bool:
        return any(x0 <= lon <= x1 and y0 <= lat <= y1 for x0, y0, x1, y1 in boxes)

    db.execute(text("DELETE FROM building_footprints WHERE s2_tile = :t"), {"t": TILE})
    db.execute(
        text(
            """
            CREATE TEMP TABLE staging_buildings (
                lon double precision, lat double precision, area_m2 double precision,
                confidence real, wkt text
            ) ON COMMIT DROP
            """
        )
    )
    raw = db.connection().connection.driver_connection
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    seen = kept = pending = 0
    started = time.time()

    def flush() -> None:
        buffer.seek(0)
        with (
            raw.cursor() as cur,
            cur.copy(
                "COPY staging_buildings (lon, lat, area_m2, confidence, wkt) "
                "FROM STDIN WITH (FORMAT CSV)"
            ) as copy,
        ):
            copy.write(buffer.read())
        buffer.seek(0)
        buffer.truncate()

    with gzip.open(RAW, "rt", newline="") as handle:
        for row in csv.DictReader(handle):
            seen += 1
            lon, lat = float(row["longitude"]), float(row["latitude"])
            if wanted(lon, lat):
                writer.writerow(
                    [lon, lat, row["area_in_meters"], row["confidence"], row["geometry"]]
                )
                kept += 1
                pending += 1
                if pending >= BATCH:
                    flush()
                    pending = 0
            if seen % 500_000 == 0:
                logger.info("  read %d, kept %d (%.0fs)", seen, kept, time.time() - started)
    if pending:
        flush()

    logger.info("read %d detections, kept %d; building geometries...", seen, kept)
    inserted = db.execute(
        text(
            """
            INSERT INTO building_footprints (geom, centre, area_m2, confidence, s2_tile)
            SELECT ST_Multi(ST_GeomFromText(wkt, 4326)),
                   ST_SetSRID(ST_MakePoint(lon, lat), 4326),
                   area_m2, confidence, :t
            FROM staging_buildings
            """
        ),
        {"t": TILE},
    ).rowcount
    db.commit()
    db.execute(text("ANALYZE building_footprints"))
    db.commit()
    logger.info("inserted %d footprints in %.0fs", inserted, time.time() - started)


if __name__ == "__main__":
    download()
    load()
