"""
Cut a small, real extract of Price Paid that can live in the repository.

The project's central claim — that a model's apparent accuracy depends mostly on
how the data is divided — is checkable in principle and, until now, not in
practice: reproducing it needed PostgreSQL, a 5.5 GB national download, an
ONSPD download, and an ingest measured in hours. Nobody reviewing a portfolio
project does that, so the claim had to be taken on trust.

This writes an extract small enough to commit and real enough to verify. Every
row is a genuine HM Land Registry transfer: the postcode, date, price, build
form, tenure and new-build flag are as recorded, and the coordinates are the
ONS postcode centroid. Both sources are Open Government Licence v3.0, which
permits redistribution with attribution, and the attribution is in the README
and under every page of the app.

It is deliberately **not** the raw national CSV with a `head -n` on it. That
file identifies an address by postcode plus PAON and SAON, and this database
keeps only the postcode and a hash of the address key — so emitting raw-format
rows would mean inventing house numbers, or putting opaque tokens in columns
that say "street". Neither is worth the convenience of reusing the bulk loader,
so the extract names its own columns and `run_demo.py` loads it.

    PYTHONPATH=src/backend python scripts/build_demo_fixture.py
"""

from __future__ import annotations

import argparse
import gzip
import logging
from pathlib import Path

from app.infrastructure.db.base import SessionLocal
from sqlalchemy import text

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

OUTPUT = Path("data/demo/price_paid_demo.csv.gz")

# Three districts, chosen for contrast rather than size: a cheap northern
# seaside town, a mid-priced historic city, and an expensive rural county. The
# cross-district fold is only interesting if the districts actually differ, and
# these span roughly a threefold gap in median price.
DISTRICTS = ("blackpool", "york", "cornwall")

# 2026 is still filling up — Price Paid registers a sale weeks to months after
# it completes — and a partial year would skew the temporal folds. 1995-1999 are
# dropped only to keep the file small; the gap is stated in the demo output.
FIRST_YEAR = 2000
LAST_YEAR = 2025

COLUMNS = (
    "address_id",
    "district",
    "postcode",
    "latitude",
    "longitude",
    "sale_date",
    "price",
    "property_type",
    "build_form",
    "tenure",
    "new_build",
)

# Stratified by district and year so every temporal fold has rows in every
# district, rather than whichever years happened to fall out of a flat sample.
QUERY = """
    WITH ranked AS (
        SELECT
            -- A dense per-file surrogate for the address, so repeat sales at one
            -- dwelling collapse to one property exactly as they do in the full
            -- database. The real key is an md5 of postcode|PAON|SAON; shipping
            -- those hashes would cost more space than the rest of the file and
            -- compress badly, and an integer carries the same grouping.
            dense_rank() OVER (ORDER BY p.sg_code_21)    AS address_id,
            v.category                                   AS district,
            p.postcode,
            round(p.latitude::numeric, 6)                AS latitude,
            round(p.longitude::numeric, 6)               AS longitude,
            v.valuation_date                             AS sale_date,
            v.market_value::bigint                       AS price,
            p.property_type,
            pa.build_form,
            pa.tenure,
            pa.new_build,
            row_number() OVER (
                PARTITION BY v.category, EXTRACT(YEAR FROM v.valuation_date)
                ORDER BY md5(v.id::text || :salt)
            ) AS position
        FROM properties p
        JOIN property_valuations v ON v.property_id = p.id
        LEFT JOIN price_paid_attributes pa ON pa.valuation_id = v.id
        WHERE p.country_code = 'GB'
          AND v.source LIKE 'land_registry%'
          AND v.market_value > 0
          AND p.latitude IS NOT NULL
          AND p.postcode IS NOT NULL
          AND v.category = ANY(:districts)
          AND EXTRACT(YEAR FROM v.valuation_date) BETWEEN :first_year AND :last_year
    )
    SELECT address_id, district, postcode, latitude, longitude, sale_date, price,
           property_type, build_form, tenure, new_build
    FROM ranked
    WHERE position <= :per_cell
    ORDER BY district, sale_date, postcode
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--per-district-year",
        type=int,
        default=310,
        help=(
            "rows per district per year. File size is roughly linear in this, and the "
            "default is chosen to stay under pre-commit's 500 KB large-file limit — "
            "raising that limit to ship more sample data would be tuning a guard to "
            "fit the commit it is meant to catch."
        ),
    )
    parser.add_argument("--salt", default="property-cortex-demo")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    db = SessionLocal()
    rows = db.execute(
        text(QUERY),
        {
            "districts": list(DISTRICTS),
            "first_year": FIRST_YEAR,
            "last_year": LAST_YEAR,
            "per_cell": args.per_district_year,
            "salt": args.salt,
        },
    ).fetchall()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(args.output, "wt", encoding="utf-8", newline="", compresslevel=9) as handle:
        handle.write(",".join(COLUMNS) + "\n")
        for row in rows:
            handle.write(
                ",".join(
                    "" if value is None else str(value).replace(",", " ")
                    for value in (
                        row.address_id,
                        row.district,
                        row.postcode,
                        row.latitude,
                        row.longitude,
                        row.sale_date,
                        row.price,
                        row.property_type,
                        row.build_form,
                        row.tenure,
                        int(row.new_build) if row.new_build is not None else None,
                    )
                )
                + "\n"
            )

    size_kb = args.output.stat().st_size / 1024
    years = {r.sale_date.year for r in rows}
    logger.info(
        "wrote %s: %d sales at %d addresses, %d districts, %d-%d, %.0f KB",
        args.output,
        len(rows),
        len({r.address_id for r in rows}),
        len({r.district for r in rows}),
        min(years),
        max(years),
        size_kb,
    )


if __name__ == "__main__":
    main()
