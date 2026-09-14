"""
Load the cadastral outline of every South African roll property's parcel.

    PYTHONPATH=src/backend python scripts/load_parcel_geometries.py [--only mosselbay]

The roll ingest asks each ArcGIS service for a parcel centroid and stores only that
point. Assigning a building footprint to a property needs the parcel itself, so this
re-reads the same services with geometry on — through ValuationRollPipeline's own
paged fetch, so the owner-data denylist guards these requests exactly as it guards
the ingest. The only attribute requested is the SG code; nothing else is stored.

A property whose own SG code has no outline — a sectional-title unit, whose code is
a unit of a scheme rather than a parcel — takes its parent parcel's, which is how the
ingest already geocodes those units. Such rows are marked `match = 'parent_parcel'`.
"""

from __future__ import annotations

import argparse
import csv
import io
import logging
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "backend"))

from app.infrastructure.db.base import SessionLocal  # noqa: E402
from app.infrastructure.pipelines.valuation_roll import (  # noqa: E402
    MUNICIPALITIES,
    ValuationRollPipeline,
)
from shapely.geometry import LinearRing, Polygon  # noqa: E402
from shapely.ops import unary_union  # noqa: E402
from sqlalchemy import text  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)


def rings_to_geometry(rings: list[list[list[float]]]):
    """
    ArcGIS polygon JSON to a shapely geometry.

    ArcGIS winds exterior rings clockwise and holes counter-clockwise, and a
    multi-part parcel is simply several exterior rings in one feature.
    """
    shells, holes = [], []
    for coords in rings or []:
        if len(coords) < 4:
            continue
        (holes if LinearRing(coords).is_ccw else shells).append(Polygon(coords))
    if not shells:
        # A service that does not honour the winding convention: treat every ring
        # as a shell rather than returning nothing.
        shells, holes = holes, []
    if not shells:
        return None
    geom = unary_union(shells)
    if holes:
        geom = geom.difference(unary_union(holes))
    return None if geom.is_empty else geom


def fetch_outlines(name: str) -> dict[str, object]:
    pipeline = ValuationRollPipeline(db=None, municipality=name)
    config = pipeline.config
    if config.get("geometry_layer"):
        layer, code_field, where = config["geometry_layer"], config["geometry_key"], "1=1"
    else:
        layer, code_field, where = (
            config["value_layer"],
            config["fields"]["sg_code_21"],
            config["where"],
        )

    features = pipeline._fetch_paged(
        layer=layer,
        out_fields=[code_field],
        where=where,
        order_by=code_field,
        want_centroid=False,
        want_geometry=True,
    )
    parts: dict[str, list] = defaultdict(list)
    for feature in features:
        code = str((feature.get("attributes") or {}).get(code_field) or "").strip().upper()
        geom = rings_to_geometry((feature.get("geometry") or {}).get("rings"))
        if code and geom is not None:
            parts[code].append(geom)
    # Oudtshoorn returns one feature per polygon of a multi-part parcel.
    return {
        code: geoms[0] if len(geoms) == 1 else unary_union(geoms) for code, geoms in parts.items()
    }


def load(name: str) -> None:
    started = time.time()
    outlines = fetch_outlines(name)
    logger.info(
        "%s: %d parcel outlines fetched (%.0fs)", name, len(outlines), time.time() - started
    )

    db = SessionLocal()
    db.execute(text("SET statement_timeout = 0"))
    source = f"valuation_roll_{name}"
    props = db.execute(
        text(
            """
            SELECT DISTINCT p.id::text, p.sg_code_21
            FROM properties p JOIN property_valuations v ON v.property_id = p.id
            WHERE v.source = :source
            """
        ),
        {"source": source},
    ).all()

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    counts = {"exact": 0, "parent_parcel": 0, "unmatched": 0}
    for prop_id, sg_code in props:
        code = (sg_code or "").strip().upper()
        geom, match = outlines.get(code), "exact"
        if geom is None:
            parent = ValuationRollPipeline._parent_parcel(code)
            geom, match = (outlines.get(parent), "parent_parcel") if parent else (None, "")
        if geom is None:
            counts["unmatched"] += 1
            continue
        counts[match] += 1
        writer.writerow([prop_id, geom.wkt, match, source])

    # Separate statements: psycopg 3 will not run two commands in one parameterised call.
    db.execute(text("DELETE FROM parcel_geometries WHERE source = :source"), {"source": source})
    db.execute(
        text(
            "CREATE TEMP TABLE staging_parcels "
            "(property_id uuid, wkt text, match text, source text) ON COMMIT DROP"
        )
    )
    raw = db.connection().connection.driver_connection
    buffer.seek(0)
    with (
        raw.cursor() as cur,
        cur.copy("COPY staging_parcels FROM STDIN WITH (FORMAT CSV)") as copy,
    ):
        copy.write(buffer.read())

    # MakeValid can return a GeometryCollection for a self-touching outline;
    # CollectionExtract keeps its polygonal part so the column type holds.
    inserted = db.execute(
        text(
            """
            INSERT INTO parcel_geometries (property_id, geom, area_m2, match, source)
            SELECT property_id, g, ST_Area(g::geography), match, source
            FROM (
                SELECT property_id, match, source,
                       ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_GeomFromText(wkt, 4326)), 3)) AS g
                FROM staging_parcels
            ) s
            WHERE NOT ST_IsEmpty(g)
            -- A parcel on a municipal boundary can appear on two rolls (one
            -- Hessequa/Mossel Bay property does). It is the same SG parcel, so
            -- the first roll's outline stands rather than failing the load.
            ON CONFLICT (property_id) DO NOTHING
            """
        )
    ).rowcount
    db.commit()
    total = len(props)
    logger.info(
        "%s: %d of %d properties have an outline — %d exact, %d via parent parcel, %d unmatched,"
        " %d already outlined by a neighbouring roll",
        name,
        inserted,
        total,
        counts["exact"],
        counts["parent_parcel"],
        counts["unmatched"],
        counts["exact"] + counts["parent_parcel"] - inserted,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=sorted(MUNICIPALITIES))
    args = parser.parse_args()
    for name in [args.only] if args.only else sorted(MUNICIPALITIES):
        load(name)
    db = SessionLocal()
    db.execute(text("ANALYZE parcel_geometries"))
    db.commit()


if __name__ == "__main__":
    main()
