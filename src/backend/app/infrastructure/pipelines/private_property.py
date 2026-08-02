import json
import logging
import re
from contextlib import suppress
from datetime import UTC, date, datetime
from decimal import Decimal

import httpx
from app.infrastructure.db.models.property import ForSaleListing
from app.infrastructure.pipelines.base import BasePipeline
from bs4 import BeautifulSoup
from sqlalchemy import insert

logger = logging.getLogger(__name__)

CAPE_TOWN_AREA_ID = "55"
BASE_URL = "https://www.privateproperty.co.za"
SEARCH_URL = f"{BASE_URL}/for-sale/western-cape/cape-town/{CAPE_TOWN_AREA_ID}"


def _clean_price(text: str) -> Decimal | None:
    cleaned = re.sub(r"[^\d]", "", text)
    if cleaned:
        return Decimal(cleaned)
    return None


def _parse_nbsp_int(text: str) -> int | None:
    cleaned = re.sub(r"[^\d]", "", text)
    if cleaned:
        try:
            return int(cleaned)
        except ValueError:
            return None
    return None


def _parse_nbsp_decimal(text: str) -> Decimal | None:
    cleaned = re.sub(r"[^\d.]", "", text.replace("m²", "").replace("m", "").strip())
    if cleaned:
        try:
            return Decimal(cleaned)
        except ValueError:
            return None
    return None


class PrivatePropertyPipeline(BasePipeline):
    """
    ETL pipeline for property for-sale listings from PrivateProperty.co.za.
    """

    def __init__(self, db):
        super().__init__(db)
        self.http_client = httpx.Client(timeout=30.0, verify=False)
        self.http_client.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml",
            }
        )

    def extract(self) -> list[dict]:
        logger.info("Extracting for-sale listings from Private Property...")
        all_listings = []
        page = 1
        max_pages = 5

        while page <= max_pages:
            url = f"{SEARCH_URL}?page={page}"
            logger.info(f"Fetching page {page}: {url}")
            try:
                resp = self.http_client.get(url, timeout=30)
                resp.raise_for_status()
            except Exception as e:
                logger.warning(f"Failed to fetch page {page}: {e}")
                break

            listings = self._parse_page(resp.text)
            if not listings:
                logger.info(f"No listings found on page {page}, stopping")
                break

            logger.info(f"Found {len(listings)} listings on page {page}")
            all_listings.extend(listings)
            page += 1

        logger.info(f"Extracted {len(all_listings)} total listings")
        return all_listings

    def _parse_page(self, html: str) -> list[dict]:
        soup = BeautifulSoup(html, "lxml")
        listings = []

        for link_tag in soup.select("a.featured-listing"):
            self._parse_listing_card(link_tag, listings)

        return listings

    def _parse_listing_card(self, tag, listings: list[dict]) -> None:
        href = tag.get("href", "")
        if not href or "/T" not in href:
            return

        listing_id_match = re.search(r"/T(\d+)", href)
        if not listing_id_match:
            return
        listing_id = listing_id_match.group(1)
        raw_id = f"PP{listing_id}"

        title = tag.get("title", "")

        listing_url = f"{BASE_URL}{href}" if href.startswith("/") else href

        json_ld_tag = tag.find("script", type="application/ld+json")
        geo = None
        address = None
        suburb = None
        city = None
        street_address = None
        bedrooms = None
        bathrooms = None
        parking = None
        image_url = None

        if json_ld_tag:
            try:
                data = json.loads(json_ld_tag.string)
                geo = data.get("geo", {})
                photos = data.get("photo") or []
                if photos and isinstance(photos, list):
                    image_url = photos[0].get("contentUrl")
                addr = data.get("address", {})
                address = addr.get("addressLocality", "")
                street_address = addr.get("streetAddress")
                if address and "," in address:
                    parts = [p.strip() for p in address.split(",")]
                    suburb = parts[0]
                    city = parts[-1] if len(parts) > 1 else None

                    for prop in data.get("additionalProperty", []):
                        name = prop.get("name", "").lower()
                        val = prop.get("value")
                        if name == "bedrooms" and val:
                            with suppress(ValueError, TypeError):
                                bedrooms = float(val)
                        elif name == "bathrooms" and val:
                            with suppress(ValueError, TypeError):
                                bathrooms = int(float(val))
                        elif name == "parking spaces" and val:
                            with suppress(ValueError, TypeError):
                                parking = int(float(val))
                        elif name == "garages" and val:
                            with suppress(ValueError, TypeError):
                                if parking is None:
                                    parking = int(float(val))
            except (json.JSONDecodeError, AttributeError):
                pass

        details = tag.find("div", class_="featured-listing__details")
        price = None
        floor_area = None
        erf_size = None

        if details:
            price_div = details.find("div", class_="featured-listing__price")
            if price_div:
                price = _clean_price(price_div.get_text())

            title_div = details.find("div", class_="featured-listing__title")
            if title_div and not suburb:
                title_text = title_div.get_text(strip=True)
                suburb_match = re.search(r"in\s+(.+)$", title_text)
                if suburb_match:
                    suburb = suburb_match.group(1).strip()

            address_div = details.find("div", class_="featured-listing__address")
            if address_div and not street_address:
                street_address = address_div.get_text(strip=True)

            features = details.find_all("span", class_="featured-listing__feature")
            for feat in features:
                feat_title = (feat.get("title") or "").lower()
                feat_text = feat.get_text(strip=True)
                if "floor size" in feat_title or "floor area" in feat_title:
                    floor_area = _parse_nbsp_decimal(feat_text)
                elif "land size" in feat_title or "erf size" in feat_title:
                    erf_size = _parse_nbsp_decimal(feat_text)

        if price is None or price <= 0:
            return

        latitude = None
        longitude = None
        if geo:
            try:
                latitude = Decimal(str(geo.get("latitude", 0)))
                longitude = Decimal(str(geo.get("longitude", 0)))
                if latitude == 0 and longitude == 0:
                    latitude = None
                    longitude = None
            except (ValueError, TypeError):
                pass

        listing = {
            "listing_id": raw_id,
            "title": title or None,
            "price": price,
            "bedrooms": int(bedrooms) if bedrooms is not None else None,
            "bathrooms": bathrooms,
            "parking": parking,
            "floor_area_sq_m": floor_area,
            "erf_size_sq_m": erf_size,
            "address": street_address or None,
            "suburb": suburb or None,
            "city": city or "Cape Town",
            "latitude": latitude,
            "longitude": longitude,
            "listing_url": listing_url,
            "image_url": image_url,
            "source": "privateproperty",
        }
        listings.append(listing)

    def transform(self, raw: list[dict]) -> list[dict]:
        logger.info(f"Transforming {len(raw)} listings...")
        seen = set()
        deduped = []
        for listing in raw:
            lid = listing["listing_id"]
            if lid in seen:
                continue
            seen.add(lid)
            deduped.append(listing)
        logger.info(f"Deduplicated to {len(deduped)} listings")
        return deduped

    def load(self, listings: list[dict]) -> int:
        if not listings:
            logger.warning("No listings to load")
            return 0

        today = date.today()
        records = []
        for listing in listings:
            records.append(
                {
                    "listing_id": listing["listing_id"],
                    "title": listing.get("title"),
                    "price": listing["price"],
                    "bedrooms": listing.get("bedrooms"),
                    "bathrooms": listing.get("bathrooms"),
                    "parking": listing.get("parking"),
                    "floor_area_sq_m": listing.get("floor_area_sq_m"),
                    "erf_size_sq_m": listing.get("erf_size_sq_m"),
                    "address": listing.get("address"),
                    "suburb": listing.get("suburb"),
                    "city": listing.get("city"),
                    "latitude": listing.get("latitude"),
                    "longitude": listing.get("longitude"),
                    "listing_url": listing.get("listing_url"),
                    "image_url": listing.get("image_url"),
                    "source": "privateproperty",
                    "listing_date": today,
                    "is_active": True,
                    "created_at": datetime.now(UTC),
                    "updated_at": datetime.now(UTC),
                }
            )

        existing = {
            row[0]
            for row in self.db.query(ForSaleListing.listing_id)
            .filter(ForSaleListing.source == "privateproperty")
            .all()
        }

        new_records = [r for r in records if r["listing_id"] not in existing]
        existing_records = [r for r in records if r["listing_id"] in existing]

        count = 0
        batch_size = 500

        if new_records:
            for i in range(0, len(new_records), batch_size):
                batch = new_records[i : i + batch_size]
                self.db.execute(insert(ForSaleListing), batch)
                self.db.commit()
                count += len(batch)
                logger.info(f"Inserted {count}/{len(new_records)} new listings...")

        if existing_records:
            for rec in existing_records:
                updates: dict = {
                    "price": rec["price"],
                    "is_active": True,
                    "updated_at": datetime.now(UTC),
                }
                if rec.get("image_url"):
                    updates["image_url"] = rec["image_url"]
                self.db.query(ForSaleListing).filter(
                    ForSaleListing.listing_id == rec["listing_id"]
                ).update(updates)
            self.db.commit()
            logger.info(f"Updated {len(existing_records)} existing listings")

        logger.info(f"Loaded {len(new_records)} new + {len(existing_records)} updated listings")
        return len(records)
