import logging
import re
import time
from datetime import UTC, date, datetime
from decimal import Decimal

import httpx
from app.infrastructure.db.models.property import ForSaleListing
from app.infrastructure.pipelines.base import BasePipeline
from bs4 import BeautifulSoup
from sqlalchemy import insert

logger = logging.getLogger(__name__)

BASE_URL = "https://rawson.co.za"
SEARCH_URL = f"{BASE_URL}/property/for-sale"
CAPE_TOWN_SUBURBS = [
    "cape town",
    "claremont",
    "rondebosch",
    "newlands",
    "rosebank",
    "mowbray",
    "observatory",
    "salt river",
    "woodstock",
    "green point",
    "sea point",
    "three anchor bay",
    "fresnaye",
    "bantry bay",
    "camps bay",
    "bakoven",
    "llandudno",
    "hout bay",
    "noordhoek",
    "kommetjie",
    "scarborough",
    "muizenberg",
    "st james",
    "kalk bay",
    "fish hoek",
    "simon's town",
    "tokai",
    "lakeside",
    "constantia",
    "wynberg",
    "kenilworth",
    "harfield village",
    "claremont upper",
    "belmont",
    "plumstead",
    "diep river",
    "southfield",
    "heathfield",
    "bergenvliet",
    "retreat",
    "steenberg",
    "grassy park",
    "lavender hill",
    "mitchells plain",
    "philippi",
    "gugulethu",
    "nyanga",
    "crossroads",
    "delft",
    "blue downs",
    "brackenfell",
    "kraaifontein",
    "kuils river",
    "bellville",
    "parow",
    "goodwood",
    "thai",
    "elsies river",
    "bishopscourt",
    "durbanville",
    "welgemoed",
    "tiervlei",
    "stikland",
    "sonstraal",
    "durbanville hills",
    "panorama",
    "plattekloof",
    "edgemead",
    "bothasig",
    "richmond estate",
    "milnerton",
    "table view",
    "blouberg",
    "west beach",
    "sunningdale",
    "parklands",
    "burgundy estate",
    "somerset west",
    "strand",
    "gordon's bay",
    "stellenbosch",
    "paarl",
    "franschhoek",
    "wellingtons",
    "malmesbury",
    "southern suburbs",
    "northern suburbs",
    "atlantic seaboard",
    "city centre",
    "gardens",
    "oro",
    "devil's peak",
    "vredehoek",
    "tamboerskloof",
    "signal hill",
    "schotschekloof",
    "bo-kaap",
    "de waterkant",
    "zonnebloem",
    "district six",
    "walmer estate",
    "fairways",
    "pinelands",
    "ndabeni",
    "montague gardens",
    "athlone",
    "crawford",
    "lanadowne",
    "southfield",
    "ottery",
    "wetton",
    "rocklands",
    "bonteheuwel",
    "manenberg",
    "heideveld",
    "surrey estate",
    "gatesville",
    "silvertown",
    "rylands",
    "primrose park",
    "belhar",
    "uvongo",
    "mfuleni",
]


def _clean_price(text: str) -> Decimal | None:
    m = re.search(r"R\s*([\d\s,]+)", text, re.I)
    if not m:
        return None
    cleaned = re.sub(r"[^\d]", "", m.group(1))
    if cleaned:
        return Decimal(cleaned)
    return None


def _is_cape_town(suburb_city: str) -> bool:
    if not suburb_city:
        return False
    lower = suburb_city.lower().strip()
    if "cape town" in lower:
        return True
    return any(sub in lower for sub in CAPE_TOWN_SUBURBS)


def _extract_suburb_city(title: str) -> tuple[str | None, str | None]:
    m = re.search(r"in\s+(.+?)(?:,?\s*(cape town|western cape))?\s*$", title, re.I)
    if m:
        suburb = m.group(1).strip()
        city = m.group(2).strip() if m.group(2) else None
        return suburb, city
    if "cape town" in title.lower():
        parts = title.split(",")
        suburb = parts[-2].strip() if len(parts) > 1 else None
        return suburb, "Cape Town"
    return None, None


class RawsonPipeline(BasePipeline):
    """ETL pipeline for property listings from Rawson Property Group."""

    def __init__(self, db):
        super().__init__(db)
        self.http_client = httpx.Client(timeout=60, follow_redirects=True, verify=False)
        self.http_client.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            }
        )

    def extract(self) -> list[dict]:
        logger.info("Extracting listings from Rawson...")
        all_listings = []
        page = 1
        max_pages = 436  # known max

        while page <= max_pages:
            url = f"{SEARCH_URL}?page={page}"
            logger.info(f"Fetching page {page}/{max_pages}...")
            resp = None
            for attempt in range(3):
                try:
                    resp = self.http_client.get(url, timeout=30)
                    resp.raise_for_status()
                    break
                except Exception as e:
                    if attempt < 2:
                        logger.warning(f"Retry {attempt + 1} for page {page}: {e}")
                        time.sleep(2**attempt)
                    else:
                        logger.warning(f"Failed page {page} after 3 attempts: {e}")
                        resp = None
            if resp is None:
                break

            soup = BeautifulSoup(resp.text, "lxml")
            cards = soup.select("div.card")
            if not cards:
                logger.info(f"No cards on page {page}, stopping")
                break

            page_listings = []
            for card in cards:
                listing = self._parse_card(card)
                if listing:
                    page_listings.append(listing)

            if not page_listings:
                logger.info(f"No parseable listings on page {page}, stopping")
                break

            logger.info(f"  Found {len(page_listings)} listings on page {page}")
            all_listings.extend(page_listings)
            page += 1

        logger.info(f"Extracted {len(all_listings)} total listings from Rawson")
        return all_listings

    def _parse_card(self, card) -> dict | None:
        title_el = card.select_one(".card__title a")
        if not title_el:
            return None

        title = title_el.get_text(strip=True)
        url = title_el["href"]
        if not url.startswith("http"):
            url = f"{BASE_URL}{url}"

        image_url = None
        img_el = card.select_one(".card__img")
        if img_el and img_el.get("data-bg"):
            image_url = img_el["data-bg"]

        listing_id_match = re.search(r"/(\d+)$", url)
        if not listing_id_match:
            return None
        listing_id = f"RAW{listing_id_match.group(1)}"

        price_el = card.find(string=re.compile(r"R\s*[\d,]+"))
        price = None
        if price_el:
            price_text = price_el.parent.get_text() if price_el.parent else str(price_el)
            price = _clean_price(price_text)

        if not price:
            return None

        suburb, city = _extract_suburb_city(title)

        bedrooms = None
        bathrooms = None
        parking = None
        brm = re.search(r"(\d+)\s*Bedroom", title, re.I)
        if brm:
            bedrooms = int(brm.group(1))
        bam = re.search(r"(\d+)\s*Bathroom", card.get_text(), re.I)
        if bam:
            bathrooms = int(bam.group(1))
        pam = re.search(r"(\d+)\s*Parking", card.get_text(), re.I)
        if pam:
            parking = int(pam.group(1))

        return {
            "listing_id": listing_id,
            "title": title,
            "price": price,
            "bedrooms": bedrooms,
            "bathrooms": bathrooms,
            "parking": parking,
            "suburb": suburb,
            "city": city,
            "listing_url": url,
            "image_url": image_url,
            "source": "rawson",
        }

    def transform(self, raw: list[dict]) -> list[dict]:
        logger.info(f"Transforming {len(raw)} listings...")
        seen = set()
        cape_town = []
        for listing in raw:
            lid = listing["listing_id"]
            if lid in seen:
                continue
            seen.add(lid)
            suburb = listing.get("suburb") or ""
            city = listing.get("city") or ""
            if _is_cape_town(suburb) or _is_cape_town(city):
                cape_town.append(listing)
        logger.info(f"{len(cape_town)} Cape Town listings after dedup/filter")
        return cape_town

    def load(self, listings: list[dict]) -> int:
        if not listings:
            logger.warning("No Cape Town listings to load")
            return 0

        today = date.today()
        records = [
            {
                "listing_id": listing["listing_id"],
                "title": listing.get("title"),
                "price": listing["price"],
                "bedrooms": listing.get("bedrooms"),
                "bathrooms": listing.get("bathrooms"),
                "parking": listing.get("parking"),
                "suburb": listing.get("suburb"),
                "city": listing.get("city") or "Cape Town",
                "listing_url": listing.get("listing_url"),
                "image_url": listing.get("image_url"),
                "source": "rawson",
                "listing_date": today,
                "is_active": True,
                "created_at": datetime.now(UTC),
                "updated_at": datetime.now(UTC),
            }
            for listing in listings
        ]

        existing = {
            row[0]
            for row in self.db.query(ForSaleListing.listing_id)
            .filter(ForSaleListing.source == "rawson")
            .all()
        }

        new_records = [r for r in records if r["listing_id"] not in existing]
        existing_records = [r for r in records if r["listing_id"] in existing]
        count = 0

        if new_records:
            for i in range(0, len(new_records), 500):
                batch = new_records[i : i + 500]
                self.db.execute(insert(ForSaleListing), batch)
                self.db.commit()
                count += len(batch)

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

        logger.info(
            f"Loaded {len(new_records)} new + {len(existing_records)} updated Rawson listings"
        )
        return len(records)
