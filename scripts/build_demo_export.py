"""
Build the static demo bundle: real data, real model output, no server.

The deployed demo is a static site. It carries no backend, so every figure it
shows has to be computed here, once, and shipped as a file. Three sources, all
of them real and all of them already in this repository or on disk:

  * `data/demo/price_paid_demo.csv.gz`      24,180 genuine HM Land Registry sales
  * `data/raw/osm/*.amenities.ndjson`       real OpenStreetMap amenities
  * `data/models/evaluation_report_GB.json` the published four-way evaluation

Nothing here is synthesised. Whatever cannot be rebuilt from local data is left
missing and recorded as missing in `manifest.json`, rather than invented.

    PYTHONPATH=src/backend python scripts/build_demo_export.py

The valuations are the one part that needs a database. The serving model reads
its amenity features through the `property_amenity_features` view, and going
through that view is the only way to be sure the demo and the application agree
about what a feature means — reimplementing it in pandas would let the two drift
apart silently. So this builds a throwaway database, exports from it, and drops
it again. It refuses any database whose name does not end in `_demo`, for the
reason `scripts/run_demo.py` gives: the development database sits on the same
server under a name one word away.
"""

from __future__ import annotations

import argparse
import gzip
import json
import logging
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import duckdb
import h3
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.run_demo import (  # noqa: E402
    DEMO_DATABASE,
    FIXTURE,
    assert_safe_to_reset,
    drop_database,
    load_fixture,
    migrate,
    reset_database,
)

logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
logger = logging.getLogger(__name__)

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "frontend/public/demo"
EVALUATION_REPORT = REPO / "data/models/evaluation_report_GB.json"
OSM_FILES = [
    REPO / "data/raw/osm/england-latest.osm.amenities.ndjson",
    REPO / "data/raw/osm/wales-latest.osm.amenities.ndjson",
]

# The extract's districts, with a margin wide enough that a reviewer panning
# just outside a town still sees amenities rather than an empty basemap.
BOX_MARGIN_DEG = 0.02

# How many worked valuations to precompute. One is what the demo has to show;
# a dozen means a reviewer who clicks a second property gets an answer, and the
# file is still a few hundred kilobytes.
N_VALUATIONS = 12


def district_boxes(fixture: Path) -> dict[str, tuple[float, float, float, float]]:
    """Bounding box per district, from the extract's own coordinates."""
    import csv

    with gzip.open(fixture, "rt", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    boxes: dict[str, tuple[float, float, float, float]] = {}
    for row in rows:
        d = row["district"]
        lat, lon = float(row["latitude"]), float(row["longitude"])
        if d not in boxes:
            boxes[d] = (lat, lat, lon, lon)
        else:
            a0, a1, o0, o1 = boxes[d]
            boxes[d] = (min(a0, lat), max(a1, lat), min(o0, lon), max(o1, lon))
    return {
        d: (a0 - BOX_MARGIN_DEG, a1 + BOX_MARGIN_DEG, o0 - BOX_MARGIN_DEG, o1 + BOX_MARGIN_DEG)
        for d, (a0, a1, o0, o1) in boxes.items()
    }


def in_any_box(lat: float, lon: float, boxes) -> bool:
    return any(a0 <= lat <= a1 and o0 <= lon <= o1 for a0, a1, o0, o1 in boxes.values())


def read_osm_amenities(boxes) -> list[dict]:
    """Real OSM amenities inside the demo districts, deduplicated by osm_id."""
    seen: set[int] = set()
    out: list[dict] = []
    for path in OSM_FILES:
        if not path.exists():
            logger.warning("  %s missing — skipping", path.name)
            continue
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                a = json.loads(line)
                if a["osm_id"] in seen or not in_any_box(a["lat"], a["lon"], boxes):
                    continue
                seen.add(a["osm_id"])
                out.append(a)
    return out


def load_amenities(session, amenities: list[dict]) -> int:
    """
    Insert OSM amenities, so the project's own feature builder can run on them.

    `load_osm_amenities.py` is not reused here: it queries the Overpass API over
    the network for a hardcoded list of South African municipalities. The local
    ndjson files hold the same shape of data for England and Wales already.
    """
    session.execute(
        text(
            """
            INSERT INTO amenities (
                id, osm_id, amenity_type, name, latitude, longitude, location, h3_8, category
            ) VALUES (
                :id, :osm_id, :amenity_type, :name, :latitude, :longitude,
                ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326), :h3_8, :category
            )
            """
        ),
        [
            {
                "id": str(uuid.uuid4()),
                "osm_id": a["osm_id"],
                "amenity_type": a["amenity_type"],
                # The column is NOT NULL-free but the UI prints it; an unnamed
                # OSM node is genuinely unnamed, so it stays null rather than
                # acquiring a label this script made up.
                "name": a.get("name"),
                "latitude": a["lat"],
                "longitude": a["lon"],
                "h3_8": a.get("h3_8") or h3.latlng_to_cell(a["lat"], a["lon"], 8),
                "category": a.get("category"),
            }
            for a in amenities
        ],
    )
    session.commit()
    return len(amenities)


def build_amenity_features(database_url: str) -> None:
    """
    Run the project's own amenity feature builder against the demo database.

    Invoked as a subprocess rather than imported: it reads its connection from
    `Settings`, which is built once at import time from the environment, so
    handing it a different DATABASE_URL means a fresh process. `--only=cells` is
    the UK path — per H3-9 cell, because UK coordinates are postcode centroids.
    """
    env = dict(os.environ)
    env["DATABASE_URL"] = database_url
    env["PYTHONPATH"] = str(REPO / "src/backend")
    subprocess.run(
        [sys.executable, str(REPO / "scripts/build_amenity_features.py"), "--only=cells"],
        check=True,
        cwd=REPO,
        env=env,
    )


SALES_QUERY = """
    SELECT p.id::text        AS property_id,
           p.latitude, p.longitude, p.h3_9, p.h3_10,
           p.property_type, p.postcode, p.location_accuracy,
           v.category        AS district,
           v.valuation_date  AS sale_date,
           v.market_value    AS price,
           pa.build_form, pa.tenure, pa.new_build
    FROM properties p
    JOIN property_valuations v ON v.property_id = p.id
    LEFT JOIN price_paid_attributes pa ON pa.valuation_id = v.id
    ORDER BY v.valuation_date
"""


def export_sales(session, out: Path) -> int:
    """
    Every sale, as the demo's own fact table.

    Exported from the database rather than straight from the CSV so that the
    property ids here are the same ones `valuations.json` carries — the demo's
    property pages join on them, and a second run of the loader would mint
    different UUIDs.
    """
    import pandas as pd

    frame = pd.read_sql(text(SALES_QUERY), session.bind)
    frame["sale_date"] = pd.to_datetime(frame["sale_date"])
    frame["price"] = frame["price"].astype(float)
    frame["new_build"] = frame["new_build"].astype("boolean")
    duckdb.connect().execute(
        "COPY frame TO ? (FORMAT parquet, COMPRESSION zstd)", [str(out / "sales.parquet")]
    )
    return len(frame)


def export_amenities(amenities: list[dict], out: Path) -> int:
    """The amenity points the map draws, as they came out of OpenStreetMap."""
    import pandas as pd

    frame = pd.DataFrame(
        [
            {
                "osm_id": a["osm_id"],
                "amenity_type": a["amenity_type"],
                "name": a.get("name"),
                "category": a.get("category"),
                "latitude": a["lat"],
                "longitude": a["lon"],
            }
            for a in amenities
        ]
    )
    duckdb.connect().execute(
        "COPY frame TO ? (FORMAT parquet, COMPRESSION zstd)", [str(out / "amenities.parquet")]
    )
    return len(frame)


def export_coverage(session, out: Path) -> dict:
    """
    What the demo holds, in the shape `/api/v1/properties/coverage` answers.

    The live endpoint reads a precomputed `coverage_by_region` table. Computing
    it here from 24,180 rows costs milliseconds, so the demo derives it rather
    than carrying another build step.
    """
    regions = (
        session.execute(
            text(
                """
                SELECT v.category                       AS municipality,
                       count(DISTINCT p.id)             AS properties,
                       count(DISTINCT p.h3_9)           AS h3_cells,
                       min(v.market_value)              AS min_value,
                       percentile_cont(0.5) WITHIN GROUP (ORDER BY v.market_value)
                                                        AS median_value,
                       max(v.market_value)              AS max_value,
                       max(extract(year FROM v.valuation_date))::int AS roll_year
                FROM properties p
                JOIN property_valuations v ON v.property_id = p.id
                GROUP BY v.category
                ORDER BY properties DESC
                """
            )
        )
        .mappings()
        .all()
    )
    types = (
        session.execute(
            text(
                """
                SELECT p.property_type,
                       count(*) AS n,
                       percentile_cont(0.5) WITHIN GROUP (ORDER BY v.market_value)
                                            AS median_value
                FROM properties p
                JOIN property_valuations v ON v.property_id = p.id
                GROUP BY p.property_type
                ORDER BY n DESC
                """
            )
        )
        .mappings()
        .all()
    )
    # Each JSON file is written with a trailing newline: pre-commit's
    # end-of-file-fixer rewrites files that lack one, which would mean the
    # bundle shows up as modified after every regeneration.
    coverage = {
        "municipalities": [
            {
                "municipality": r["municipality"],
                "properties": r["properties"],
                "h3_cells": r["h3_cells"],
                "min_value": float(r["min_value"]),
                "median_value": float(r["median_value"]),
                "max_value": float(r["max_value"]),
                "roll_year": r["roll_year"],
            }
            for r in regions
        ],
        "property_types": [
            {
                "property_type": r["property_type"],
                "n": r["n"],
                "median_value": float(r["median_value"]),
            }
            for r in types
        ],
        "total_properties": sum(r["properties"] for r in regions),
    }
    (out / "coverage.json").write_text(json.dumps(coverage, indent=1) + "\n")
    return coverage


MAP_COVERAGE_QUERY = """
    WITH latest AS (
        SELECT DISTINCT ON (v.property_id)
               v.property_id, v.market_value, v.valuation_date, v.category
        FROM property_valuations v
        ORDER BY v.property_id, v.valuation_date DESC
    )
    SELECT v.category AS municipality,
           count(*) AS properties_count,
           min(v.market_value) AS min_value,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY v.market_value) AS median_value,
           max(v.market_value) AS max_value,
           max(extract(year FROM v.valuation_date))::int AS roll_year,
           -- Identical to scripts/build_coverage_summary.py, deliberately: the
           -- area is from the CONVEX hull because a concave one understates the
           -- ground a district covers, while the drawn shape is the concave one
           -- because it is the footprint of the properties actually held and
           -- not an official administrative boundary.
           round((st_area(st_convexhull(st_collect(p.location))::geography) / 1e6)::numeric)
               AS area_km2,
           st_y(st_centroid(st_collect(p.location))) AS centre_lat,
           st_x(st_centroid(st_collect(p.location))) AS centre_lng,
           st_asgeojson(st_simplify(st_concavehull(st_collect(p.location), 0.85), 0.002))
               AS hull
    FROM properties p
    JOIN latest v ON v.property_id = p.id
    WHERE p.location IS NOT NULL
    GROUP BY 1
    ORDER BY properties_count DESC
"""


def export_map_coverage(session, out: Path) -> int:
    """
    The district footprints the evaluation page draws, as GeoJSON.

    Without this the page captioned itself "0 districts" over an empty map: the
    coverage map is a separate endpoint from the coverage table, and serving one
    is not serving the other.
    """
    rows = session.execute(text(MAP_COVERAGE_QUERY)).mappings().all()
    collection = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": json.loads(row["hull"]) if row["hull"] else None,
                "properties": {
                    "municipality": row["municipality"],
                    "properties_count": row["properties_count"],
                    "min_value": float(row["min_value"]),
                    "median_value": float(row["median_value"]),
                    "max_value": float(row["max_value"]),
                    "roll_year": row["roll_year"],
                    "area_km2": float(row["area_km2"]),
                    "centre": [float(row["centre_lng"]), float(row["centre_lat"])],
                },
            }
            for row in rows
        ],
    }
    (out / "map_coverage.json").write_text(json.dumps(collection) + "\n")
    return len(collection["features"])


CANDIDATE_QUERY = """
    WITH latest AS (
        SELECT DISTINCT ON (v.property_id)
               v.property_id, v.market_value, v.valuation_date, v.category
        FROM property_valuations v
        ORDER BY v.property_id, v.valuation_date DESC
    ),
    -- Three CTEs rather than one select: Postgres refuses a window function
    -- inside another window's PARTITION BY ("window functions are not allowed
    -- in window definitions"), so the band has to be materialised before
    -- anything can rank within it.
    banded AS (
        SELECT l.*,
               ntile(:per_district) OVER (
                   PARTITION BY l.category ORDER BY l.market_value
               ) AS price_band
        FROM latest l
    ),
    ranked AS (
        SELECT b.*,
               row_number() OVER (
                   PARTITION BY b.category, b.price_band
                   ORDER BY b.valuation_date DESC
               ) AS recency
        FROM banded b
    )
    SELECT property_id::text AS property_id, category, market_value, valuation_date
    FROM ranked
    WHERE recency = 1
    ORDER BY category, price_band
"""


def export_valuations(session, out: Path, n: int) -> dict:
    """
    Precompute real model output for a spread of real sales.

    This is the demo's one worked valuation, a dozen times over. Each one is the
    fitted serving model's own `explain()` — the same call the live
    `/api/v1/ml/valuation/{id}` makes — so the prediction, the conformal
    interval and the SHAP contributions are the model's, not this script's.

    Every property here sits in a district the model trained on, because all
    three of the extract's districts are among the sixteen. That is recorded
    rather than glossed: a prediction on known ground is the 0.679 case, not the
    0.175 one, and the demo says so beside the number.
    """
    from app.infrastructure.ml.serving.valuation_model import (
        ValuationModel,
        load_property_row,
    )

    model = ValuationModel.load()
    per_district = max(1, n // 3)
    candidates = (
        session.execute(text(CANDIDATE_QUERY), {"per_district": per_district}).mappings().all()
    )

    valuations: list[dict] = []
    failures: list[dict] = []
    feature_sources: dict[str, str] = {}
    for candidate in candidates:
        property_id = candidate["property_id"]
        row = load_property_row(session, property_id, country="GB")
        if row is None:
            failures.append({"property_id": property_id, "reason": "no row served"})
            continue
        # Which features the database actually answered for, before the model
        # substitutes training medians for the ones it did not. Recorded per
        # group so the demo can label an imputed feature as imputed instead of
        # presenting a median as a measurement.
        if not feature_sources:
            feature_sources = classify_features(row)
        try:
            explanation = model.explain(row)
        except Exception as error:  # noqa: BLE001 - recorded, not swallowed
            failures.append({"property_id": property_id, "reason": str(error)})
            continue
        explanation["demo"] = {
            "district": candidate["category"],
            "sale_date": str(candidate["valuation_date"]),
            "recorded_price": float(candidate["market_value"]),
            "district_in_training_set": True,
        }
        valuations.append(explanation)

    payload = {
        "valuations": valuations,
        "feature_sources": feature_sources,
        "failures": failures,
    }
    (out / "valuations.json").write_text(json.dumps(payload, indent=1, default=str) + "\n")
    return payload


def classify_features(row) -> dict[str, str]:
    """
    Label every serving feature `measured` or `training_median`.

    The serving model fills amenity and environment columns with the medians it
    was fitted on when the database has none, and leaves building columns as
    NaN for LightGBM to route. Reading that off the row is how the demo can be
    honest about it per feature rather than in a disclaimer.
    """
    import pandas as pd

    groups = {
        "amenity": [
            "dist_education_m",
            "dist_health_m",
            "dist_retail_m",
            "dist_food_m",
            "dist_recreation_m",
            "dist_transport_m",
            "dist_finance_m",
            "dist_safety_m",
            "dist_community_m",
            "dist_rail_m",
            "nearest_amenity_m",
            "amenity_count_1km",
            "amenity_count_2km",
        ],
        "environment": ["dist_coast_m", "elevation_m", "terrain_roughness_m"],
        "building": [
            "building_count",
            "building_footprint_m2",
            "largest_building_m2",
            "footprint_ratio",
        ],
        "price_paid": ["build_form", "tenure", "new_build"],
    }
    sources: dict[str, str] = {}
    for group, columns in groups.items():
        for column in columns:
            value = row.get(column)
            missing = value is None or (isinstance(value, float) and pd.isna(value))
            if not missing:
                sources[column] = "measured"
            elif group == "building":
                sources[column] = "absent"
            else:
                sources[column] = "training_median"
    return sources


def git_commit() -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            cwd=REPO,
        ).stdout.strip()
    except (subprocess.CalledProcessError, OSError):
        return None


def write_manifest(out: Path, counts: dict, coverage: dict, valuations: dict) -> None:
    """
    What the bundle is, where every number came from, and what it cannot show.

    The demo renders this. A caveat that lives only in a commit message is not a
    caveat a reviewer will ever read.
    """
    report = json.loads(EVALUATION_REPORT.read_text())
    manifest = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "git_commit": git_commit(),
        "counts": counts,
        "districts": [m["municipality"] for m in coverage["municipalities"]],
        "sources": [
            {
                "name": "HM Land Registry Price Paid",
                "file": "data/demo/price_paid_demo.csv.gz",
                "licence": "Open Government Licence v3.0",
                "attribution": (
                    "Contains HM Land Registry data (c) Crown copyright and database "
                    "right 2026, licensed under the Open Government Licence v3.0."
                ),
                "rows": counts["sales"],
            },
            {
                "name": "ONS Postcode Directory (postcode centroids)",
                "licence": "Open Government Licence v3.0",
                "attribution": (
                    "Contains OS data (c) Crown copyright and database right 2026; "
                    "contains Royal Mail data (c) Royal Mail copyright and database "
                    "right 2026; source: Office for National Statistics licensed "
                    "under the Open Government Licence v3.0."
                ),
            },
            {
                "name": "OpenStreetMap amenities",
                "file": "data/raw/osm/*.amenities.ndjson",
                "licence": "Open Database License (ODbL) 1.0",
                "attribution": "(c) OpenStreetMap contributors",
                "rows": counts["amenities"],
            },
            {
                "name": "Published evaluation report",
                "file": "data/models/evaluation_report_GB.json",
                "generated_at": report.get("generated_at"),
                "evaluated_rows": report["dataset"]["valuations"],
                "districts": len(report["dataset"]["regions_evaluated"]),
            },
        ],
        # The published model, serving the precomputed valuations.
        "model": {
            "trained_on_rows": (
                valuations["valuations"][0]["model"]["training_rows"]
                if valuations["valuations"]
                else None
            ),
            "trained_at": (
                valuations["valuations"][0]["model"]["trained_at"]
                if valuations["valuations"]
                else None
            ),
            "feature_sources": valuations["feature_sources"],
        },
        "caveats": [
            "Seeded, public data only. Nothing here belongs to a real customer, "
            "and no account can be created or reached from this demo.",
            "Read-only by construction: this is a static site with no backend, "
            "so there is nothing to write to.",
            "The map and the property pages hold 3 districts and "
            f"{counts['sales']:,} sales. The evaluation table beside them is the "
            f"published run over {report['dataset']['valuations']:,} sales across "
            f"{len(report['dataset']['regions_evaluated'])} districts. The two are "
            "different scales and are labelled separately.",
            "All three demo districts are inside the sixteen the model trained "
            "on, so a valuation shown here is in-sample geography — the "
            "spatial-block case, not the cross-district one.",
            "Environment features (coast distance, elevation, terrain) and "
            "building-footprint features could not be rebuilt from local data. "
            "The model substitutes the medians it was fitted on, and each "
            "feature says which it is.",
            "1995-1999 and 2026 are absent from the extract.",
        ],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument(
        "--database-url",
        default=(
            f"postgresql+psycopg://property_cortex:property_cortex@localhost:5432/{DEMO_DATABASE}"
        ),
    )
    parser.add_argument("--valuations", type=int, default=N_VALUATIONS)
    parser.add_argument(
        "--keep", action="store_true", help="leave the demo database in place afterwards"
    )
    parser.add_argument(
        "--reuse",
        action="store_true",
        help="export from an existing demo database without rebuilding it",
    )
    args = parser.parse_args()

    if not args.fixture.exists():
        raise SystemExit(f"{args.fixture} not found")
    if not EVALUATION_REPORT.exists():
        raise SystemExit(f"{EVALUATION_REPORT} not found")
    assert_safe_to_reset(args.database_url)

    started = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    logger.info("Property Cortex — building the static demo bundle\n")

    boxes = district_boxes(args.fixture)
    logger.info("1/7 reading OSM amenities for %d districts", len(boxes))
    amenities = read_osm_amenities(boxes)
    logger.info("  %d amenities inside the district boxes", len(amenities))

    if not args.reuse:
        logger.info("2/7 resetting %s", args.database_url.rsplit("/", 1)[-1])
        reset_database(args.database_url)
        logger.info("3/7 running migrations")
        migrate(args.database_url)

    engine = create_engine(args.database_url)
    session = sessionmaker(bind=engine)()

    if not args.reuse:
        logger.info("4/7 loading %s", args.fixture)
        n_properties, n_sales = load_fixture(session, args.fixture)
        logger.info("  %d sales at %d addresses", n_sales, n_properties)
        logger.info("5/7 loading amenities and building features (the slow part)")
        load_amenities(session, amenities)
        build_amenity_features(args.database_url)
    else:
        logger.info("2-5/7 reusing the existing demo database")

    logger.info("6/7 exporting")
    n_sales = export_sales(session, args.out)
    n_amenities = export_amenities(amenities, args.out)
    coverage = export_coverage(session, args.out)
    n_districts = export_map_coverage(session, args.out)
    shutil.copyfile(EVALUATION_REPORT, args.out / "evaluation.json")
    valuations = export_valuations(session, args.out, args.valuations)
    logger.info(
        "  %d sales, %d amenities, %d district hulls, %d valuations (%d failed)",
        n_sales,
        n_amenities,
        n_districts,
        len(valuations["valuations"]),
        len(valuations["failures"]),
    )
    for failure in valuations["failures"]:
        logger.warning("  failed: %s — %s", failure["property_id"], failure["reason"])

    logger.info("7/7 writing manifest")
    counts = {
        "sales": n_sales,
        "properties": coverage["total_properties"],
        "amenities": n_amenities,
        "valuations": len(valuations["valuations"]),
    }
    write_manifest(args.out, counts, coverage, valuations)

    for path in sorted(args.out.iterdir()):
        logger.info("  %-20s %8.1f KB", path.name, path.stat().st_size / 1024)
    logger.info("\nDone in %.0fs.", time.time() - started)

    session.close()
    engine.dispose()
    if not args.keep and not args.reuse:
        drop_database(args.database_url)


if __name__ == "__main__":
    main()
