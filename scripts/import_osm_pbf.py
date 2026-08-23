"""
Import amenities for a whole country from a Geofabrik .osm.pbf extract.

`load_osm_amenities.py` asks the Overpass API for one bounding box at a time.
That is the right tool for a town — it needs no download and returns in seconds —
and it is the wrong tool for a country. Overpass enforces per-query area and
timeout limits, and a request covering England either times out or is refused;
one of the twenty district boxes already failed with a 504 mid-run.

Geofabrik publishes the same OpenStreetMap data as regional extracts. England is
a 1.6GB .pbf, Wales 146MB, and reading them locally has no rate limit, no
timeout and no dependency on somebody else's server staying up.

The tag mapping is imported from `load_osm_amenities` rather than restated, so
the two paths can never drift into disagreeing about what counts as `retail`.

    curl -L -o data/raw/osm/england-latest.osm.pbf \\
      https://download.geofabrik.de/europe/united-kingdom/england-latest.osm.pbf
    PYTHONPATH=src/backend python scripts/import_osm_pbf.py data/raw/osm/*.pbf

Data is © OpenStreetMap contributors, licensed under the ODbL.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "backend"))

import h3  # noqa: E402
import osmium  # noqa: E402
from app.infrastructure.db.base import SessionLocal  # noqa: E402
from load_osm_amenities import (  # noqa: E402
    CATEGORY_BY_TAG,
    LEISURE_CATEGORIES,
    LEISURE_PREFERENCE_CATEGORIES,
    NATURAL_CATEGORIES,
    PUBLIC_TRANSPORT_CATEGORIES,
    RAILWAY_CATEGORIES,
    SHOP_CATEGORIES,
)
from sqlalchemy import text  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

# Which OSM key each mapping applies to, in the order they are tried. A feature
# tagged both `amenity=pub` and `leisure=garden` is a pub.
TAG_SOURCES: list[tuple[str, dict[str, str]]] = [
    ("amenity", CATEGORY_BY_TAG),
    ("shop", SHOP_CATEGORIES),
    ("railway", RAILWAY_CATEGORIES),
    ("public_transport", PUBLIC_TRANSPORT_CATEGORIES),
    ("natural", NATURAL_CATEGORIES),
    ("leisure", {**LEISURE_PREFERENCE_CATEGORIES, **LEISURE_CATEGORIES}),
]

COPY_BATCH = 100_000


def classify(tags) -> tuple[str, str] | None:
    """Return (category, amenity_type), or None if this is not something we keep."""
    for key, mapping in TAG_SOURCES:
        value = tags.get(key)
        if value and value in mapping:
            return mapping[value], value
    return None


class AmenityHandler(osmium.SimpleHandler):
    """
    Collect matching features as points.

    Ways and relations are reduced to a representative point rather than kept as
    geometry: every consumer of this table asks "how far is the nearest one",
    and the centroid of a school's grounds answers that as well as its outline
    does, without needing the full node cache a geometry build would require.
    """

    def __init__(self, writer):
        super().__init__()
        self.writer = writer
        self.kept = 0
        self.seen: set[int] = set()

    def _add(self, obj, lon: float, lat: float, kind: int = 0) -> None:
        # A way and a node can share an id, so namespace by object type the same
        # way the Overpass path does.
        if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
            return
        match = classify(obj.tags)
        if match is None:
            return
        category, amenity_type = match
        # A node and a way can share an id, so namespace by kind before
        # de-duplicating — otherwise a way silently overwrites a node.
        key = obj.id * 10 + kind
        if key in self.seen:
            return
        self.seen.add(key)
        self.writer(
            osm_id=key,
            amenity_type=amenity_type,
            name=(obj.tags.get("name") or "")[:200],
            lat=lat,
            lon=lon,
            category=category,
        )
        self.kept += 1

    def node(self, n) -> None:
        if n.location.valid():
            self._add(n, n.location.lon, n.location.lat, kind=0)

    def way(self, w) -> None:
        """
        A school, park or supermarket is usually a closed way, not a node.

        Reduced to the mean of its nodes rather than a true centroid: the file is
        read with `locations=True`, so node coordinates are already resolved, and
        for a distance-to-nearest question the difference between a polygon's
        centroid and the average of its boundary is far below the accuracy of the
        property positions being measured against it.
        """
        if len(w.nodes) < 2:
            return
        lats, lons = [], []
        for node in w.nodes:
            if node.location.valid():
                lats.append(node.location.lat)
                lons.append(node.location.lon)
        if not lats:
            return
        self._add(w, sum(lons) / len(lons), sum(lats) / len(lats), kind=1)


def _bounds(paths: list[Path]) -> dict[str, float]:
    """The lat/lon extent of the rows about to be imported, from their caches."""
    lats: list[float] = []
    lons: list[float] = []
    for path in paths:
        cache = path if path.suffix == ".ndjson" else path.with_suffix(".amenities.ndjson")
        if not cache.exists():
            raise SystemExit(f"{cache} not found; parse first with --parse-only")
        for line in cache.open():
            row = json.loads(line)
            lats.append(row["lat"])
            lons.append(row["lon"])
    if not lats:
        raise SystemExit("no rows to import")
    # A small margin, so an amenity sitting exactly on the old extent's edge is
    # still replaced rather than left behind as a duplicate.
    return {
        "min_lat": min(lats) - 0.01,
        "max_lat": max(lats) + 0.01,
        "min_lon": min(lons) - 0.01,
        "max_lon": max(lons) + 0.01,
    }


def parse_to_cache(path: Path) -> Path:
    """
    Parse a .pbf to newline-delimited JSON without touching the database.

    Parsing is CPU-bound and takes ~16 minutes for England; inserting is
    database work. Splitting them means a long parse can run alongside an
    unrelated database job — such as the amenity feature build, which reads the
    very table a --replace import truncates — instead of waiting for it.
    """
    cache = path.with_suffix(".amenities.ndjson")
    started = time.time()
    logger.info("parsing %s (%.1f GB) -> %s", path.name, path.stat().st_size / 1e9, cache.name)
    with cache.open("w") as sink:

        def writer(_out=sink, **row) -> None:
            row["h3_8"] = h3.latlng_to_cell(row["lat"], row["lon"], 8)
            _out.write(json.dumps(row) + "\n")

        handler = AmenityHandler(writer)
        handler.apply_file(str(path), locations=True)
    logger.info("  %d amenities in %.0fs", handler.kept, time.time() - started)
    return cache


def load_cache(db, cache: Path) -> int:
    rows = [json.loads(line) for line in cache.open()]
    logger.info("inserting %d amenities from %s", len(rows), cache.name)
    return _insert(db, rows)


def run(paths: list[Path], replace: bool = False) -> None:
    db = SessionLocal()
    if replace:
        # Delete only what this import covers, NOT the whole table.
        #
        # This used to TRUNCATE. "National import replaces bbox imports" sounded
        # reasonable and was wrong: the nation in question was England and Wales,
        # and the truncate wiped South Africa's amenities too. Every South
        # African property then measured its nearest school at 9,622km — in
        # England — because that was the closest one left.
        #
        # The bounding box of the incoming rows is the honest definition of what
        # this import is replacing.
        bbox = _bounds(paths)
        deleted = db.execute(
            text(
                """
                DELETE FROM amenities
                WHERE latitude BETWEEN :min_lat AND :max_lat
                  AND longitude BETWEEN :min_lon AND :max_lon
                """
            ),
            bbox,
        ).rowcount
        db.commit()
        logger.info(
            "cleared %d amenities within the incoming extent "
            "(lat %.2f..%.2f, lon %.2f..%.2f); other regions untouched",
            deleted,
            bbox["min_lat"],
            bbox["max_lat"],
            bbox["min_lon"],
            bbox["max_lon"],
        )
    total = 0
    for path in paths:
        if not path.exists():
            raise SystemExit(f"{path} not found")
        started = time.time()
        logger.info("reading %s (%.1f GB)", path.name, path.stat().st_size / 1e9)
        rows: list[dict] = []

        def writer(_sink: list[dict] = rows, **row) -> None:
            row["h3_8"] = h3.latlng_to_cell(row["lat"], row["lon"], 8)
            _sink.append(row)

        handler = AmenityHandler(writer)
        handler.apply_file(str(path), locations=True)
        logger.info("  %d amenities in %.0fs", handler.kept, time.time() - started)
        total += _insert(db, rows)

    logger.info("inserted/updated %d amenities", total)
    for row in db.execute(
        text("SELECT category, count(*) n FROM amenities GROUP BY 1 ORDER BY 2 DESC")
    ):
        logger.info("  %-14s %d", row.category, row.n)


def _insert(db, rows: list[dict]) -> int:
    if not rows:
        return 0
    written = 0
    for start in range(0, len(rows), COPY_BATCH):
        chunk = rows[start : start + COPY_BATCH]
        db.execute(
            text(
                """
                INSERT INTO amenities
                    (id, osm_id, amenity_type, name, latitude, longitude,
                     location, h3_8, category, created_at)
                SELECT gen_random_uuid(), v.osm_id, v.amenity_type, v.name,
                       v.lat, v.lon,
                       ST_SetSRID(ST_MakePoint(v.lon, v.lat), 4326),
                       v.h3_8, v.category, now()
                FROM jsonb_to_recordset(CAST(:payload AS jsonb)) AS v(
                    osm_id bigint, amenity_type text, name text,
                    lat double precision, lon double precision,
                    h3_8 text, category text)
                ON CONFLICT (osm_id) DO UPDATE SET
                    amenity_type = EXCLUDED.amenity_type,
                    name = EXCLUDED.name,
                    category = EXCLUDED.category,
                    location = EXCLUDED.location
                """
            ),
            {"payload": _json(chunk)},
        )
        db.commit()
        written += len(chunk)
        logger.info("  %d / %d", written, len(rows))
    return written


def _json(rows: list[dict]) -> str:
    return json.dumps(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help=".osm.pbf files to read")
    parser.add_argument(
        "--replace",
        action="store_true",
        help="delete existing amenities within the incoming extent before inserting",
    )
    parser.add_argument(
        "--parse-only",
        action="store_true",
        help="parse to a .ndjson cache without touching the database",
    )
    parser.add_argument(
        "--from-cache",
        action="store_true",
        help="insert from previously parsed .ndjson caches",
    )
    args = parser.parse_args()

    if args.parse_only:
        for path in args.paths:
            parse_to_cache(path)
        return

    if args.from_cache:
        db = SessionLocal()
        if args.replace:
            bbox = _bounds(args.paths)
            deleted = db.execute(
                text(
                    """
                    DELETE FROM amenities
                    WHERE latitude BETWEEN :min_lat AND :max_lat
                      AND longitude BETWEEN :min_lon AND :max_lon
                    """
                ),
                bbox,
            ).rowcount
            db.commit()
            logger.info(
                "cleared %d amenities within the incoming extent; other regions untouched",
                deleted,
            )
        total = 0
        for path in args.paths:
            cache = path if path.suffix == ".ndjson" else path.with_suffix(".amenities.ndjson")
            total += load_cache(db, cache)
        logger.info("inserted %d amenities", total)
        for row in db.execute(
            text("SELECT category, count(*) n FROM amenities GROUP BY 1 ORDER BY 2 DESC")
        ):
            logger.info("  %-14s %d", row.category, row.n)
        return

    run(args.paths, replace=args.replace)


if __name__ == "__main__":
    main()
