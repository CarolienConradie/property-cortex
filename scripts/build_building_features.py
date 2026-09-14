"""
Build per-property building features from footprints and parcel outlines.

    PYTHONPATH=src/backend python scripts/build_building_features.py [--min-confidence 0.781]

A footprint belongs to the parcel its centre point falls inside. Testing the centre
rather than overlap means a building straddling a boundary is counted once, for the
parcel holding most of it, instead of for both neighbours.

The confidence floor is a real trade-off in this data. Open Buildings publishes
per-tile thresholds, and for tile 1dd:

  precision 90%   confidence >= 0.961   1,145 of 3.29m detections kept
  precision 85%   confidence >= 0.824   1.14m kept
  precision 80%   confidence >= 0.781   1.74m kept

The recommended 90% floor keeps almost nothing here, so the default is the 80%
floor: roughly one retained detection in five may not be a building, and the model
evaluation — not this script — decides whether the signal survives that.

Only properties with a parcel outline get a row. A property without one (all of
Oudtshoorn, whose ArcGIS service was emptied in August 2026) is absent here and
reaches the model as missing, which is not the same as "no buildings" and must not
be filled as zero.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "backend"))

from app.infrastructure.db.base import SessionLocal  # noqa: E402
from sqlalchemy import text  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

DEFAULT_MIN_CONFIDENCE = 0.781  # the tile's published 80%-precision threshold


def build(min_confidence: float) -> None:
    db = SessionLocal()
    db.execute(text("SET statement_timeout = 0"))
    started = time.time()
    db.execute(text("TRUNCATE property_building_features"))
    inserted = db.execute(
        text(
            """
            INSERT INTO property_building_features (
                property_id, min_confidence, building_count, building_footprint_m2,
                largest_building_m2, footprint_ratio
            )
            SELECT pg.property_id,
                   :min_confidence,
                   count(b.id),
                   coalesce(sum(b.area_m2), 0),
                   coalesce(max(b.area_m2), 0),
                   coalesce(sum(b.area_m2), 0) / nullif(pg.area_m2, 0)
            FROM parcel_geometries pg
            LEFT JOIN building_footprints b
                   ON ST_Contains(pg.geom, b.centre)
                  AND b.confidence >= :min_confidence
            GROUP BY pg.property_id, pg.area_m2
            """
        ),
        {"min_confidence": min_confidence},
    ).rowcount
    db.commit()

    summary = db.execute(
        text(
            """
            SELECT count(*) AS n,
                   count(*) FILTER (WHERE building_count > 0) AS with_buildings,
                   percentile_cont(0.5) WITHIN GROUP (ORDER BY building_footprint_m2)
                       FILTER (WHERE building_count > 0) AS median_footprint
            FROM property_building_features
            """
        )
    ).one()
    logger.info(
        "built %d rows at confidence >= %.3f in %.0fs: %d with at least one building, "
        "median footprint %.0f m² among those",
        inserted,
        min_confidence,
        time.time() - started,
        summary.with_buildings,
        summary.median_footprint or 0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-confidence", type=float, default=DEFAULT_MIN_CONFIDENCE)
    build(parser.parse_args().min_confidence)
