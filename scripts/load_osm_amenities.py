"""
Import real OpenStreetMap amenities for the municipalities we hold valuations for.

The OSMImportPipeline downloads the whole South Africa Geofabrik extract and
imports the entire country with osm2pgsql. That is the right tool for national
coverage and the wrong one for a handful of Western Cape towns, so this script queries
the free Overpass API for the bounding boxes we actually care about — the same
approach scripts/load_fire_data.py already uses.

    PYTHONPATH=src/backend python scripts/load_osm_amenities.py
    PYTHONPATH=src/backend python scripts/load_osm_amenities.py --municipality oudtshoorn

Amenities are what the residual analysis suggests the valuation model is
missing: the rolls carry land extent and use category, but nothing about what
is near a property.
"""

import argparse
import logging
import time

import h3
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

# Bounding boxes (south, west, north, east) padded around the valuation-roll
# extents measured from the properties table.
MUNICIPALITY_BBOX = {
    "oudtshoorn": (-33.90, 21.95, -33.40, 22.60),
    "theewaterskloof": (-34.50, 18.90, -33.85, 20.05),
    "mosselbay": (-34.40, 21.55, -33.80, 22.40),
    "hessequa": (-34.45, 20.70, -33.80, 21.85),
    # United Kingdom — the six Price Paid districts
    "brighton": (50.79, -0.28, 50.92, 0.00),
    "bournemouth": (50.68, -2.05, 50.83, -1.72),
    "york": (53.88, -1.20, 54.05, -0.95),
    "cornwall": (49.90, -5.80, 50.95, -4.15),
    "hull": (53.68, -0.45, 53.82, -0.22),
    "blackpool": (53.76, -3.10, 53.90, -2.95),
    # The ten districts added in the second Price Paid expansion. Boxes are the
    # administrative extent rounded outwards — a property near a boundary should
    # still find the school on the other side of it.
    "birmingham": (52.38, -2.03, 52.61, -1.71),
    "leeds": (53.69, -1.80, 53.95, -1.29),
    "sheffield": (53.30, -1.80, 53.50, -1.30),
    "liverpool": (53.32, -3.02, 53.50, -2.80),
    "bradford": (53.72, -2.05, 53.96, -1.65),
    "wiltshire": (50.94, -2.37, 51.70, -1.49),
    "county-durham": (54.40, -2.35, 54.92, -1.20),
    "buckinghamshire": (51.45, -1.15, 52.15, -0.45),
    "north-yorkshire": (53.85, -2.55, 54.60, -0.40),
    "somerset": (50.85, -3.85, 51.35, -2.25),
}

# OSM tag -> the category the feature store and UI group by. Only amenities a
# property valuation could plausibly depend on; this is not a full OSM import.
CATEGORY_BY_TAG = {
    "school": "education",
    "kindergarten": "education",
    "college": "education",
    "university": "education",
    "hospital": "health",
    "clinic": "health",
    "doctors": "health",
    "pharmacy": "health",
    "police": "safety",
    "fire_station": "safety",
    "restaurant": "food",
    "cafe": "food",
    "fast_food": "food",
    "bar": "food",
    "pub": "food",
    "bank": "finance",
    "atm": "finance",
    "fuel": "transport",
    "bus_station": "transport",
    "place_of_worship": "community",
    "community_centre": "community",
    "library": "community",
    "townhall": "community",
    "post_office": "community",
}

SHOP_CATEGORIES = {
    "supermarket": "retail",
    "convenience": "retail",
    "mall": "retail",
    "department_store": "retail",
    "hardware": "retail",
    "doityourself": "retail",
}

# Rail and tram access is one of the strongest price drivers in UK markets and a
# meaningful one in SA towns. Kept separate from `transport` (fuel, bus station)
# because "walk to a train" and "drive to a filling station" are different goods.
# Natural features people actually shortlist on. These may never improve the
# model — a beach premium is largely already priced into surrounding sales, so
# the neighbourhood feature absorbs it — but "I want to be near a beach" is a
# preference the product must be able to rank on, and it cannot rank on a
# feature that was never collected.
NATURAL_CATEGORIES = {
    "beach": "beach",
    "peak": "viewpoint",
}

LEISURE_PREFERENCE_CATEGORIES = {
    "marina": "waterfront",
    "nature_reserve": "nature",
}

RAILWAY_CATEGORIES = {
    "station": "rail",
    "halt": "rail",
    "tram_stop": "rail",
}

PUBLIC_TRANSPORT_CATEGORIES = {
    "station": "rail",
}

LEISURE_CATEGORIES = {
    "park": "recreation",
    "playground": "recreation",
    "sports_centre": "recreation",
    "pitch": "recreation",
    "fitness_centre": "recreation",
    "golf_course": "recreation",
}


def build_query(bbox: tuple[float, float, float, float]) -> str:
    south, west, north, east = bbox
    b = f"{south},{west},{north},{east}"
    amenity_values = "|".join(CATEGORY_BY_TAG)
    shop_values = "|".join(SHOP_CATEGORIES)
    leisure_values = "|".join(LEISURE_CATEGORIES)
    railway_values = "|".join(RAILWAY_CATEGORIES)
    natural_values = "|".join(NATURAL_CATEGORIES)
    leisure_pref_values = "|".join(LEISURE_PREFERENCE_CATEGORIES)
    # `nwr` covers nodes, ways and relations; `out center` gives one point per
    # feature regardless of geometry type.
    return f"""
    [out:json][timeout:180];
    (
      nwr["amenity"~"^({amenity_values})$"]({b});
      nwr["shop"~"^({shop_values})$"]({b});
      nwr["leisure"~"^({leisure_values})$"]({b});
      nwr["railway"~"^({railway_values})$"]({b});
      nwr["natural"~"^({natural_values})$"]({b});
      nwr["leisure"~"^({leisure_pref_values})$"]({b});
    );
    out center tags;
    """


def fetch(query: str) -> list[dict]:
    last_error: Exception | None = None
    for url in OVERPASS_MIRRORS:
        try:
            logger.info("  querying %s", url.split("/")[2])
            response = httpx.post(url, data={"data": query}, timeout=240.0)
            response.raise_for_status()
            return response.json().get("elements", [])
        except Exception as exc:  # mirrors rate-limit and time out routinely
            last_error = exc
            logger.warning("  mirror failed (%s), trying next", type(exc).__name__)
            time.sleep(2)
    raise RuntimeError(f"all Overpass mirrors failed: {last_error}")


def classify(tags: dict) -> tuple[str, str] | None:
    if (value := tags.get("amenity")) in CATEGORY_BY_TAG:
        return value, CATEGORY_BY_TAG[value]
    if (value := tags.get("shop")) in SHOP_CATEGORIES:
        return value, SHOP_CATEGORIES[value]
    if (value := tags.get("leisure")) in LEISURE_CATEGORIES:
        return value, LEISURE_CATEGORIES[value]
    if (value := tags.get("railway")) in RAILWAY_CATEGORIES:
        return value, RAILWAY_CATEGORIES[value]
    if (value := tags.get("natural")) in NATURAL_CATEGORIES:
        return value, NATURAL_CATEGORIES[value]
    if (value := tags.get("leisure")) in LEISURE_PREFERENCE_CATEGORIES:
        return value, LEISURE_PREFERENCE_CATEGORIES[value]
    return None


def coordinates(element: dict) -> tuple[float, float] | None:
    if element.get("type") == "node":
        lat, lon = element.get("lat"), element.get("lon")
    else:
        center = element.get("center") or {}
        lat, lon = center.get("lat"), center.get("lon")
    return (lat, lon) if lat is not None and lon is not None else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--municipality", choices=sorted(MUNICIPALITY_BBOX), default=None)
    args = parser.parse_args()

    targets = [args.municipality] if args.municipality else sorted(MUNICIPALITY_BBOX)
    db = SessionLocal()
    total = 0

    for name in targets:
        logger.info("\n%s", name)
        elements = fetch(build_query(MUNICIPALITY_BBOX[name]))
        logger.info("  %d raw OSM features", len(elements))

        rows = []
        skipped_no_geom = 0
        skipped_unclassified = 0
        for element in elements:
            classified = classify(element.get("tags", {}))
            if not classified:
                skipped_unclassified += 1
                continue
            point = coordinates(element)
            if not point:
                skipped_no_geom += 1
                continue
            lat, lon = point
            amenity_type, category = classified
            rows.append(
                {
                    "osm_id": element["id"],
                    "amenity_type": amenity_type,
                    "category": category,
                    "name": (element.get("tags", {}).get("name") or None),
                    "lat": lat,
                    "lon": lon,
                    "h3_8": h3.latlng_to_cell(lat, lon, 8),
                }
            )

        # Ways and relations can share an id with a node, so de-duplicate on the
        # unique osm_id index before insert.
        unique = {r["osm_id"]: r for r in rows}
        logger.info(
            "  %d usable (%d unclassified, %d without geometry, %d duplicate ids)",
            len(unique),
            skipped_unclassified,
            skipped_no_geom,
            len(rows) - len(unique),
        )

        for row in unique.values():
            db.execute(
                text(
                    """
                    INSERT INTO amenities
                        (id, osm_id, amenity_type, name, latitude, longitude,
                         location, h3_8, category, created_at)
                    VALUES
                        (gen_random_uuid(), :osm_id, :amenity_type, :name, :lat, :lon,
                         ST_SetSRID(ST_MakePoint(:lon, :lat), 4326), :h3_8, :category, now())
                    ON CONFLICT (osm_id) DO UPDATE SET
                        amenity_type = EXCLUDED.amenity_type,
                        name = EXCLUDED.name,
                        category = EXCLUDED.category
                    """
                ),
                row,
            )
        db.commit()
        total += len(unique)

    breakdown = db.execute(
        text("SELECT category, count(*) FROM amenities GROUP BY 1 ORDER BY 2 DESC")
    ).all()
    logger.info("\nloaded %d amenities", total)
    for category, count in breakdown:
        logger.info("  %-14s %s", category, count)


if __name__ == "__main__":
    main()
