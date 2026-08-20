"""
Load the ONS Postcode Directory into a local lookup table.

Price Paid ships a postcode and no coordinate, so every UK property has to be
geocoded before it can be mapped or given a spatial feature. Until now that was
done by calling postcodes.io in batches of 100. That is fine for a handful of
districts — it resolved 156,769 postcodes for sixteen of them — but England and
Wales hold roughly 1.8 million live postcodes, which is ~18,000 HTTP round trips
and most of a day, against a free service nobody is paying to hammer.

The ONSPD is the same underlying data (Code-Point Open via Gridlink) published by
ONS as one file under the Open Government Licence. Loading it once turns
geocoding from an API call per batch into a SQL join, which is the difference
between "a few districts" and "the whole country".

    https://geoportal.statistics.gov.uk/datasets/3080229224424c9cb53c0b48f5a64d27

Usage:
    PYTHONPATH=src/backend python scripts/load_onspd.py
"""

from __future__ import annotations

import csv
import io
import logging
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "backend"))

from app.infrastructure.db.base import SessionLocal  # noqa: E402
from sqlalchemy import text  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

ZIP_PATH = Path("data/raw/uk/ONSPD_FEB_2026.zip")
MEMBER = "Data/ONSPD_FEB_2026_UK.csv"

# Columns we keep. The file carries 50+, nearly all of them administrative
# geography codes this project has no use for.
WANTED = ("pcds", "lat", "long", "ctry25cd", "doterm")

# ONS uses these for postcodes it cannot place — Channel Islands, Isle of Man,
# and a handful of others. Stored as NULL rather than as a real point in the
# North Sea, which is where (99.999999, 0.0) actually lands.
NULL_LAT = "99.999999"

COPY_BATCH = 50_000


def main() -> None:
    if not ZIP_PATH.exists():
        raise SystemExit(
            f"{ZIP_PATH} not found. Download it first:\n"
            "  curl -L -o data/raw/uk/ONSPD_FEB_2026.zip "
            "'https://www.arcgis.com/sharing/rest/content/items/"
            "3080229224424c9cb53c0b48f5a64d27/data'"
        )

    db = SessionLocal()
    # Dropped rather than IF NOT EXISTS: a new ONSPD release retires postcodes as
    # well as adding them, and an upsert would leave the retired ones behind.
    db.execute(text("DROP TABLE IF EXISTS postcode_lookup"))
    db.execute(
        text(
            """
            CREATE TABLE postcode_lookup (
                postcode      text PRIMARY KEY,
                latitude      double precision,
                longitude     double precision,
                country_code  text,
                terminated    boolean NOT NULL DEFAULT false
            )
            """
        )
    )
    db.commit()

    raw = db.connection().connection.driver_connection
    total = kept = no_coords = 0

    with zipfile.ZipFile(ZIP_PATH) as archive, archive.open(MEMBER) as handle:
        reader = csv.DictReader(io.TextIOWrapper(handle, encoding="latin-1"))
        missing = [c for c in WANTED if c not in (reader.fieldnames or [])]
        if missing:
            raise SystemExit(f"ONSPD is missing expected columns {missing}; layout changed.")

        buffer = io.StringIO()
        writer = csv.writer(buffer)

        def flush() -> None:
            buffer.seek(0)
            with (
                raw.cursor() as cur,
                cur.copy(
                    "COPY postcode_lookup (postcode, latitude, longitude, country_code, terminated) "
                    "FROM STDIN WITH (FORMAT CSV)"
                ) as copy,
            ):
                copy.write(buffer.read())
            buffer.seek(0)
            buffer.truncate()

        for row in reader:
            total += 1
            postcode = (row["pcds"] or "").strip().upper()
            if not postcode:
                continue
            lat, lng = (row["lat"] or "").strip(), (row["long"] or "").strip()
            if lat.startswith(NULL_LAT) or not lat or not lng:
                lat = lng = ""
                no_coords += 1
            writer.writerow(
                [
                    postcode.replace(" ", ""),
                    lat,
                    lng,
                    (row["ctry25cd"] or "").strip(),
                    bool((row["doterm"] or "").strip()),
                ]
            )
            kept += 1
            if kept % COPY_BATCH == 0:
                flush()
                if kept % 500_000 == 0:
                    logger.info("  %d postcodes", kept)
        flush()

    raw.commit()
    db.execute(text("ANALYZE postcode_lookup"))
    db.commit()

    counts = db.execute(
        text(
            """
            SELECT count(*) AS n,
                   count(*) FILTER (WHERE latitude IS NOT NULL) AS located,
                   count(*) FILTER (WHERE NOT terminated) AS live
            FROM postcode_lookup
            """
        )
    ).one()
    logger.info(
        "loaded %d postcodes (%d read, %d located, %d live, %d without coordinates)",
        counts.n,
        total,
        counts.located,
        counts.live,
        no_coords,
    )
    for row in db.execute(
        text(
            "SELECT country_code, count(*) n FROM postcode_lookup "
            "GROUP BY 1 ORDER BY 2 DESC LIMIT 6"
        )
    ):
        logger.info("  %s %d", row.country_code, row.n)


if __name__ == "__main__":
    main()
