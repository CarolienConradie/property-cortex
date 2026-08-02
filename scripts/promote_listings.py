"""Promote for-sale listings (matching tracked suburbs) into the properties table.

For listings that match one of the tracked suburbs:
  - if the listing has real coordinates, use them with location_accuracy='exact'
  - otherwise fall back to the suburb centroid with location_accuracy='suburb'
  - the listing is linked back via for_sale_listings.property_id

Run from repo root:
    ./.venv/bin/python scripts/promote_listings.py
"""

import logging
import random
import uuid
from datetime import UTC, datetime

from sqlalchemy import create_engine, text

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

DATABASE_URL = "postgresql+psycopg://property_cortex:property_cortex@localhost:5432/property_cortex"


def main() -> None:
    engine = create_engine(DATABASE_URL)
    with engine.begin() as conn:
        suburbs = {
            r[0]: (r[1], r[2], r[3])
            for r in conn.execute(text("SELECT code, name, latitude, longitude FROM suburbs"))
        }
        listings = conn.execute(
            text(
                """
                SELECT id, listing_id, title, description, price, bedrooms, bathrooms,
                       parking, floor_area_sq_m, erf_size_sq_m, address, suburb, city,
                       latitude, longitude, source
                FROM for_sale_listings
                WHERE is_active = true
                  AND suburb IN (
                      SELECT name FROM suburbs
                  )
                ORDER BY listing_id
                """
            )
        ).fetchall()

    by_name = {name.lower(): (code, lat, lon) for code, (name, lat, lon) in suburbs.items()}
    exact = 0
    estimated = 0
    linked = 0

    with engine.begin() as conn:
        for row in listings:
            listing_id, suburb = row[1], (row[11] or "").strip()
            match = by_name.get(suburb.lower())
            if not match:
                continue
            sub_code, sub_lat, sub_lon = match

            lat = row[13]
            lon = row[14]
            accuracy = "exact"
            if lat is None or lon is None:
                if sub_lat is None or sub_lon is None:
                    logger.warning(f"listing {listing_id}: no suburb centroid, skipping")
                    continue
                lat = float(sub_lat) + random.uniform(-0.002, 0.002)
                lon = float(sub_lon) + random.uniform(-0.002, 0.002)
                accuracy = "suburb"
                estimated += 1
            else:
                exact += 1

            prop_id = uuid.uuid4()
            sg_code = f"FSL-{listing_id[:17]}"
            prop_type = (
                "apartment"
                if (row[2] or "").lower().find("apart") >= 0
                or (row[10] or "").lower().find("flat") >= 0
                else "house"
            )

            existing = conn.execute(
                text("SELECT id FROM properties WHERE sg_code_21 = :sg"),
                {"sg": sg_code},
            ).fetchone()
            if existing:
                prop_id = existing[0]
                conn.execute(
                    text(
                        """
                        UPDATE properties SET
                            latitude = :lat, longitude = :lon,
                            location = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326),
                            location_accuracy = :accuracy,
                            updated_at = :now
                        WHERE id = :pid
                        """
                    ),
                    {
                        "lat": lat,
                        "lon": lon,
                        "accuracy": accuracy,
                        "now": datetime.now(UTC),
                        "pid": prop_id,
                    },
                )
            else:
                conn.execute(
                    text(
                        """
                        INSERT INTO properties
                            (id, sg_code_21, suburb_code, property_type, erf_number,
                             latitude, longitude, location, location_accuracy,
                             bedrooms, bathrooms, parking,
                             floor_area_sq_m, erf_size_sq_m, condition, created_at, updated_at)
                        VALUES
                            (:id, :sg, :sub, :ptype, :erf,
                             :lat, :lon, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326), :accuracy,
                             :beds, :baths, :park,
                             :floor, :erf_size, :condition, :now, :now)
                        """
                    ),
                    {
                        "id": prop_id,
                        "sg": sg_code,
                        "sub": sub_code,
                        "ptype": prop_type,
                        "erf": str(row[1])[-9:] if row[1] else str(random.randint(1, 9999)),
                        "lat": lat,
                        "lon": lon,
                        "accuracy": accuracy,
                        "beds": row[5],
                        "baths": row[6],
                        "park": row[7],
                        "floor": row[8],
                        "erf_size": row[9],
                        "condition": "Good",
                        "now": datetime.now(UTC),
                    },
                )

            conn.execute(
                text("UPDATE for_sale_listings SET property_id = :pid WHERE id = :lid"),
                {"pid": prop_id, "lid": row[0]},
            )
            linked += 1

    total = None
    with engine.connect() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM properties")).scalar()
    logger.info(
        f"Done: {exact} exact, {estimated} estimated, {linked} listings linked. "
        f"Total properties now {total}"
    )


if __name__ == "__main__":
    main()
