"""Load Cape Town wildfire (veldfire) risk zones from OpenStreetMap.

Pulls vegetated wildland — forest/wood, scrub/fynbos, heath, grassland, and
nature reserves — from the free Overpass API. These are the areas that carry
Cape Town's fire season; properties near them sit in the wildland-urban
interface. Each polygon gets a categorical ``risk_level`` from its vegetation.

Run from repo root:
    ./.venv/bin/python scripts/load_fire_data.py
"""

import logging
import uuid

import httpx
from sqlalchemy import create_engine, text

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

DATABASE_URL = "postgresql+psycopg://property_cortex:property_cortex@localhost:5432/property_cortex"
# Tried in order; the first that responds wins (mirrors go up and down).
OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

# Cape Town metro bounding box (south, west, north, east)
BBOX = "(-34.25,18.30,-33.75,18.75)"

# Vegetation/landcover -> wildfire risk level. Denser, drier fuel = higher risk.
RISK_BY_VEG = {
    "wood": "high",
    "forest": "high",
    "scrub": "high",  # fynbos is mapped as scrub and burns readily
    "heath": "high",
    "grassland": "medium",
    "scree": "low",
    "nature_reserve": "high",
    "protected_area": "high",
}

QUERY = f"""
[out:json][timeout:180];
(
  way["natural"~"^(wood|scrub|heath|grassland|scree)$"]{BBOX};
  way["landuse"="forest"]{BBOX};
  way["leisure"="nature_reserve"]{BBOX};
  way["boundary"="protected_area"]{BBOX};
);
out geom;
"""


def _ring_wkt(geometry: list[dict]) -> str | None:
    """Build a closed polygon ring WKT from an Overpass way `geometry` array."""
    pts = [(g["lon"], g["lat"]) for g in geometry if "lon" in g and "lat" in g]
    if len(pts) < 3:
        return None
    if pts[0] != pts[-1]:
        pts.append(pts[0])  # close the ring
    coords = ", ".join(f"{lon} {lat}" for lon, lat in pts)
    return f"POLYGON(({coords}))"


def _classify(tags: dict) -> tuple[str, str]:
    veg = (
        tags.get("natural")
        or tags.get("landuse")
        or ("nature_reserve" if tags.get("leisure") == "nature_reserve" else None)
        or ("protected_area" if tags.get("boundary") == "protected_area" else None)
        or "vegetation"
    )
    return veg, RISK_BY_VEG.get(veg, "medium")


def main() -> None:
    logger.info("Querying Overpass for Cape Town wildland vegetation...")
    headers = {"User-Agent": "property-cortex/1.0 (fire-risk loader)", "Accept": "*/*"}
    elements = None
    for url in OVERPASS_MIRRORS:
        try:
            resp = httpx.post(url, data={"data": QUERY}, headers=headers, timeout=200)
            resp.raise_for_status()
            elements = resp.json().get("elements", [])
            logger.info("Overpass mirror %s returned %d ways", url, len(elements))
            break
        except Exception as exc:  # noqa: BLE001 - try the next mirror
            logger.warning("Overpass mirror %s failed: %s", url, exc)
    if elements is None:
        raise RuntimeError("All Overpass mirrors failed; try again later.")

    engine = create_engine(DATABASE_URL)
    inserted = 0
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM fire_risk_zones WHERE source = 'osm_overpass'"))
        for el in elements:
            if el.get("type") != "way" or "geometry" not in el:
                continue
            wkt = _ring_wkt(el["geometry"])
            if not wkt:
                continue
            tags = el.get("tags", {})
            veg, risk = _classify(tags)
            conn.execute(
                text(
                    """
                    INSERT INTO fire_risk_zones
                        (id, name, veg_type, risk_level, source, geometry, created_at)
                    VALUES
                        (:id, :name, :veg, :risk, 'osm_overpass',
                         ST_SetSRID(ST_GeomFromText(:wkt), 4326), now())
                    """
                ),
                {
                    "id": uuid.uuid4(),
                    "name": tags.get("name"),
                    "veg": veg[:40],
                    "risk": risk,
                    "wkt": wkt,
                },
            )
            inserted += 1

    logger.info("Inserted %d fire-risk zones", inserted)


if __name__ == "__main__":
    main()
