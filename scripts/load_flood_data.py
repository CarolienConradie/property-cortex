"""Load City of Cape Town water features (watercourse + waterbodies) as flood zones.

Pulls Open Watercourse (polylines) and Stormwater Waterbodies (polygons) from the
CCT Open Data FeatureServer and stores them in flood_zones. These physical water
features represent flood-prone areas.

Run from repo root:
    ./.venv/bin/python scripts/load_flood_data.py
"""

import json
import logging
import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import create_engine, text

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

DATABASE_URL = "postgresql+psycopg://property_cortex:property_cortex@localhost:5432/property_cortex"
BASE = "https://citymaps.capetown.gov.za/agsext/rest/services/Theme_Based/ODP_SPLIT_3/FeatureServer"
PAGE_SIZE = 2000

SOURCES = [
    {
        "layer": 8,
        "feature_type": "watercourse",
        "source": "cct_open_watercourse",
        "name_field": "OWC_DSCR",
        "desc_field": "RVR_NAME",
        "catchment_field": "CTMT",
    },
    {
        "layer": 16,
        "feature_type": "waterbody",
        "source": "cct_stormwater_waterbodies",
        "name_field": "WTLD_NAME",
        "desc_field": "WTLD_TYPE",
        "catchment_field": "CTMT",
    },
]


def fetch_features(layer: int) -> list[dict]:
    features = []
    offset = 0
    while True:
        params = {
            "f": "geojson",
            "where": "1=1",
            "outFields": "*",
            "returnGeometry": "true",
            "outSR": 4326,
            "resultOffset": offset,
            "resultRecordCount": PAGE_SIZE,
        }
        r = httpx.get(f"{BASE}/{layer}/query", params=params, timeout=120, verify=False)
        r.raise_for_status()
        d = r.json()
        batch = d.get("features", [])
        features.extend(batch)
        logger.info(f"layer {layer}: fetched {len(features)} (last batch {len(batch)})")
        if len(batch) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    return features


def main() -> None:
    engine = create_engine(DATABASE_URL)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM flood_zones"))

    all_features = []
    for src in SOURCES:
        logger.info(f"Fetching layer {src['layer']} ({src['feature_type']})...")
        features = fetch_features(src["layer"])
        logger.info(f"layer {src['layer']}: {len(features)} features")
        all_features.append((src, features))

    records = []
    for src, features in all_features:
        for f in features:
            geom = f.get("geometry")
            if not geom:
                continue
            props = f.get("properties", {})
            records.append(
                {
                    "id": uuid.uuid4(),
                    "feature_type": src["feature_type"],
                    "name": props.get(src["name_field"]) or None,
                    "description": props.get(src["desc_field"]) or None,
                    "catchment": props.get(src["catchment_field"]) or None,
                    "source": src["source"],
                    "geometry": json.dumps(geom),
                    "created_at": datetime.now(UTC),
                }
            )

    logger.info(f"Inserting {len(records)} flood zones...")
    with engine.begin() as conn:
        for i in range(0, len(records), 500):
            batch = records[i : i + 500]
            conn.execute(
                text(
                    """
                    INSERT INTO flood_zones
                        (id, feature_type, name, description, catchment, source, geometry, created_at)
                    VALUES
                        (:id, :feature_type, :name, :description, :catchment, :source,
                         ST_SetSRID(ST_GeomFromGeoJSON(:geometry), 4326), :created_at)
                    """
                ),
                batch,
            )
    logger.info(f"Loaded {len(records)} flood zones")


if __name__ == "__main__":
    main()
