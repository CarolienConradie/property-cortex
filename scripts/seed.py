"""Seed the database with development data for Cape Town."""

import random
from datetime import date, timedelta

from app.infrastructure.db.models.amenity import Amenity, PublicTransportStop, Road
from app.infrastructure.db.models.analytics import CensusData, CrimeRecord, EconomicIndicator
from app.infrastructure.db.models.auth import User
from app.infrastructure.db.models.geography import Municipality, Province, Street, Suburb
from app.infrastructure.db.models.property import (
    Property,
    PropertySale,
    PropertyValuation,
    RentalListing,
)
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

DATABASE_URL = "postgresql+psycopg://property_cortex:property_cortex@localhost:5432/property_cortex"

PROVINCES = [
    {"code": "WC", "name": "Western Cape", "area_sq_km": 129462, "population": 7342000},
    {"code": "EC", "name": "Eastern Cape", "area_sq_km": 168966, "population": 6728000},
    {"code": "NC", "name": "Northern Cape", "area_sq_km": 372889, "population": 1314000},
    {"code": "FS", "name": "Free State", "area_sq_km": 129825, "population": 2956000},
    {"code": "KZN", "name": "KwaZulu-Natal", "area_sq_km": 94361, "population": 11755000},
    {"code": "NW", "name": "North West", "area_sq_km": 104882, "population": 4167000},
    {"code": "GP", "name": "Gauteng", "area_sq_km": 18178, "population": 16401000},
    {"code": "MP", "name": "Mpumalanga", "area_sq_km": 76495, "population": 5220000},
    {"code": "LP", "name": "Limpopo", "area_sq_km": 125755, "population": 5988000},
]

SUBURBS = [
    {
        "code": "CPT-CBD",
        "name": "Cape Town City Centre",
        "lat": -33.9249,
        "lon": 18.4241,
        "population": 9500,
        "avg_income": 650000,
        "crime_index": 45.0,
    },
    {
        "code": "CPT-GBA",
        "name": "Green Point",
        "lat": -33.9067,
        "lon": 18.4042,
        "population": 12500,
        "avg_income": 720000,
        "crime_index": 35.0,
    },
    {
        "code": "CPT-WTC",
        "name": "Waterfront",
        "lat": -33.9036,
        "lon": 18.4100,
        "population": 3200,
        "avg_income": 950000,
        "crime_index": 25.0,
    },
    {
        "code": "CPT-SEA",
        "name": "Sea Point",
        "lat": -33.9167,
        "lon": 18.3833,
        "population": 18500,
        "avg_income": 780000,
        "crime_index": 30.0,
    },
    {
        "code": "CPT-CSN",
        "name": "Camps Bay",
        "lat": -33.9513,
        "lon": 18.3826,
        "population": 8500,
        "avg_income": 1200000,
        "crime_index": 20.0,
    },
    {
        "code": "CPT-RND",
        "name": "Rondebosch",
        "lat": -33.9632,
        "lon": 18.4744,
        "population": 15000,
        "avg_income": 580000,
        "crime_index": 28.0,
    },
    {
        "code": "CPT-NWT",
        "name": "Newlands",
        "lat": -33.9785,
        "lon": 18.4506,
        "population": 8000,
        "avg_income": 850000,
        "crime_index": 22.0,
    },
    {
        "code": "CPT-CRH",
        "name": "Claremont",
        "lat": -33.9797,
        "lon": 18.4656,
        "population": 22000,
        "avg_income": 520000,
        "crime_index": 32.0,
    },
    {
        "code": "CPT-OBS",
        "name": "Observatory",
        "lat": -33.9370,
        "lon": 18.4720,
        "population": 12000,
        "avg_income": 420000,
        "crime_index": 42.0,
    },
    {
        "code": "CPT-WDS",
        "name": "Woodstock",
        "lat": -33.9260,
        "lon": 18.4450,
        "population": 15000,
        "avg_income": 350000,
        "crime_index": 48.0,
    },
    {
        "code": "CPT-GDN",
        "name": "Gardens",
        "lat": -33.9290,
        "lon": 18.4110,
        "population": 9000,
        "avg_income": 700000,
        "crime_index": 30.0,
    },
    {
        "code": "CPT-CON",
        "name": "Constantia",
        "lat": -34.0260,
        "lon": 18.4460,
        "population": 14000,
        "avg_income": 1100000,
        "crime_index": 18.0,
    },
    {
        "code": "CPT-MZB",
        "name": "Muizenberg",
        "lat": -34.1080,
        "lon": 18.4710,
        "population": 11000,
        "avg_income": 380000,
        "crime_index": 44.0,
    },
    {
        "code": "CPT-BLV",
        "name": "Bellville",
        "lat": -33.8980,
        "lon": 18.6300,
        "population": 32000,
        "avg_income": 340000,
        "crime_index": 46.0,
    },
    {
        "code": "CPT-DBV",
        "name": "Durbanville",
        "lat": -33.8300,
        "lon": 18.6500,
        "population": 28000,
        "avg_income": 620000,
        "crime_index": 26.0,
    },
    {
        "code": "CPT-HTB",
        "name": "Hout Bay",
        "lat": -34.0470,
        "lon": 18.3560,
        "population": 18000,
        "avg_income": 560000,
        "crime_index": 38.0,
    },
    {
        "code": "CPT-KEN",
        "name": "Kenilworth",
        "lat": -33.9990,
        "lon": 18.4720,
        "population": 16000,
        "avg_income": 540000,
        "crime_index": 30.0,
    },
    {
        "code": "CPT-MIL",
        "name": "Milnerton",
        "lat": -33.8740,
        "lon": 18.5000,
        "population": 24000,
        "avg_income": 480000,
        "crime_index": 35.0,
    },
]

STREETS_BY_SUBURB = {
    "CPT-CBD": ["Adderley Street", "St Georges Mall", "Bree Street", "Long Street", "Wale Street"],
    "CPT-GBA": [
        "Main Road",
        "Beach Road",
        "Somerset Road",
        "Glengariff Road",
        "Fritz Sonnenberg Road",
    ],
    "CPT-WTC": ["Dock Road", "Portswood Road", "Breakwater Lane", "Somerset Road"],
    "CPT-SEA": ["Main Road", "Beach Road", "Regent Road", "Strand Street", "Clarens Road"],
    "CPT-CSN": [
        "Victoria Road",
        "Camper Bay Avenue",
        "Glen Beach Road",
        "Bakoven Drive",
        "Beta Road",
    ],
    "CPT-RND": ["Main Road", "Belmont Road", "Camp Ground Road", "Dean Street", "Rugby Road"],
    "CPT-NWT": ["Main Road", "Dean Street", "Kildare Road", "Newlands Avenue", "Surrey Road"],
    "CPT-CRH": ["Main Road", "Dreyer Street", "Lansdowne Road", "Harfield Road", "Belvedere Road"],
    "CPT-OBS": ["Lower Main Road", "Station Road", "Trill Road", "Nuttall Road", "Anson Street"],
    "CPT-WDS": [
        "Albert Road",
        "Victoria Road",
        "Sir Lowry Road",
        "Roodebloem Road",
        "Gympie Street",
    ],
    "CPT-GDN": [
        "Kloof Street",
        "Orange Street",
        "Gardens Centre",
        "Mill Street",
        "Hatfield Street",
    ],
    "CPT-CON": [
        "Constantia Main Road",
        "Ladies Mile",
        "Spaanschemat River Road",
        "Brommersvlei Road",
        "Monterey Drive",
    ],
    "CPT-MZB": ["Beach Road", "Main Road", "Atlantic Road", "Palmer Road", "York Road"],
    "CPT-BLV": [
        "Voortrekker Road",
        "Durban Road",
        "Kruskal Avenue",
        "Carl Cronje Drive",
        "Tyger Valley",
    ],
    "CPT-DBV": [
        "Wellington Road",
        "Durbanville Main Road",
        "Race Course Road",
        "Oxford Street",
        "Vygeboom Drive",
    ],
    "CPT-HTB": ["Main Road", "Victoria Avenue", "Beach Road", "Princess Street", "Empire Avenue"],
    "CPT-KEN": ["Main Road", "Rosmead Avenue", "Second Avenue", "Wetton Road", "Stanhope Road"],
    "CPT-MIL": ["Koeberg Road", "Marine Drive", "Loxton Road", "Pienaar Road", "Racecourse Road"],
}

PROPERTY_TYPES = ["house", "apartment", "townhouse", "duplex", "penthouse"]
AMENITY_TYPES = [
    ("school", "education"),
    ("hospital", "healthcare"),
    ("clinic", "healthcare"),
    ("pharmacy", "healthcare"),
    ("supermarket", "shopping"),
    ("mall", "shopping"),
    ("park", "recreation"),
    ("gym", "recreation"),
    ("library", "education"),
    ("police", "emergency"),
    ("fire_station", "emergency"),
    ("bank", "financial"),
    ("restaurant", "dining"),
    ("cafe", "dining"),
    ("petrol_station", "services"),
]

ROAD_TYPES = ["residential", "secondary", "primary", "tertiary", "service"]
TRANSPORT_TYPES = ["bus", "train", "minibus", "taxi"]

CRIME_CATEGORIES = ["burglary", "robbery", "assault", "theft", "vehicle_theft", "drug_related"]

ECONOMIC_INDICATORS = [
    ("REPO", "Repo Rate", 8.25, "monthly", "SARB"),
    ("PRIME", "Prime Rate", 11.75, "monthly", "SARB"),
    ("CPI", "Consumer Price Index", 5.9, "monthly", "StatsSA"),
    ("GDP_GR", "GDP Growth Rate", 1.2, "quarterly", "StatsSA"),
    ("UNEMP", "Unemployment Rate", 32.1, "quarterly", "StatsSA"),
    ("PROP_INDEX", "Property Price Index", 4.2, "monthly", "FNB"),
    ("CONS_CONF", "Consumer Confidence", -5.0, "quarterly", "BER"),
]


def seed_database():
    engine = create_engine(DATABASE_URL)
    with Session(engine) as session:
        _seed_provinces(session)
        municipality_code = _seed_municipality(session)
        _seed_suburbs(session, municipality_code)
        _seed_streets(session)
        _seed_properties(session)
        _seed_sales(session)
        _seed_valuations(session)
        _seed_rentals(session)
        _seed_amenities(session)
        _seed_roads(session)
        _seed_transport(session)
        _seed_crime(session)
        _seed_economics(session)
        _seed_census(session)
        _seed_user(session)
        session.commit()
        print("Seed complete!")


def _seed_provinces(session):
    if session.query(Province).count() > 0:
        print("Provinces already seeded, skipping.")
        return
    for p in PROVINCES:
        session.add(
            Province(
                code=p["code"],
                name=p["name"],
                area_sq_km=p["area_sq_km"],
                population=p["population"],
            )
        )
    session.flush()
    print(f"Created {len(PROVINCES)} provinces")


def _seed_municipality(session):
    if session.query(Municipality).count() > 0:
        return session.query(Municipality).first().code
    m = Municipality(
        code="CPT",
        name="City of Cape Town",
        province_code="WC",
        municipality_type="Metropolitan",
        area_sq_km=2461,
        population=4331700,
    )
    session.add(m)
    session.flush()
    print("Created City of Cape Town municipality")
    return m.code


def _seed_suburbs(session, municipality_code):
    if session.query(Suburb).count() > 0:
        print("Suburbs already seeded, skipping.")
        return
    for s in SUBURBS:
        session.add(
            Suburb(
                code=s["code"],
                name=s["name"],
                municipality_code=municipality_code,
                province_code="WC",
                population=s["population"],
                avg_income=s["avg_income"],
                crime_index=s["crime_index"],
                latitude=s["lat"],
                longitude=s["lon"],
            )
        )
    session.flush()
    print(f"Created {len(SUBURBS)} suburbs")


def _seed_streets(session):
    if session.query(Street).count() > 0:
        print("Streets already seeded, skipping.")
        return
    for suburb_code, street_names in STREETS_BY_SUBURB.items():
        for i, name in enumerate(street_names):
            code = f"{suburb_code}-S{i:03d}"
            session.add(Street(code=code, name=name, suburb_code=suburb_code))
    session.flush()
    print("Created streets")


def _seed_properties(session):
    if session.query(Property).count() > 0:
        print("Properties already seeded, skipping.")
        return
    streets = session.query(Street).all()
    properties_per_street = max(2, 20 // len(streets)) if streets else 5
    suburbs_by_code = {s["code"]: s for s in SUBURBS}
    count = 0
    for street in streets:
        suburb = suburbs_by_code.get(street.suburb_code)
        for _j in range(properties_per_street):
            if suburb:
                base_lat = suburb["lat"] + random.uniform(-0.01, 0.01)
                base_lon = suburb["lon"] + random.uniform(-0.01, 0.01)
            else:
                base_lat = -33.92 + random.uniform(-0.05, 0.05)
                base_lon = 18.40 + random.uniform(-0.05, 0.05)
            prop_type = random.choice(PROPERTY_TYPES)
            bedrooms = random.choices([1, 2, 3, 4, 5], weights=[5, 20, 35, 25, 15])[0]
            bathrooms = min(bedrooms - 1 if bedrooms > 1 else 1, 4)
            erf_size = random.choices(
                [200, 350, 500, 750, 1000, 1500], weights=[15, 25, 25, 20, 10, 5]
            )[0]
            floor_area = int(erf_size * random.uniform(0.3, 0.6))
            year_built = random.randint(1960, 2024)
            session.add(
                Property(
                    sg_code_21=f"{street.code}-P{count:04d}",
                    street_code=street.code,
                    suburb_code=street.suburb_code,
                    property_type=prop_type,
                    erf_number=str(random.randint(1, 9999)),
                    latitude=base_lat,
                    longitude=base_lon,
                    location=f"SRID=4326;POINT({base_lon} {base_lat})",
                    erf_size_sq_m=erf_size,
                    floor_area_sq_m=floor_area,
                    bedrooms=bedrooms,
                    bathrooms=bathrooms,
                    parking=random.randint(0, 3),
                    garage=random.choices([0, 1, 2], weights=[20, 60, 20])[0],
                    has_pool=random.choice([True, False]),
                    has_security=True,
                    has_fibre=random.choice([True, False]),
                    has_solar=random.choices([True, False], weights=[30, 70])[0],
                    has_inverter=random.choices([True, False], weights=[20, 80])[0],
                    has_borehole=random.random() < 0.1,
                    is_estate="estate" in (prop_type if prop_type else ""),
                    zoning="Residential",
                    year_built=year_built,
                    condition=random.choice(["Excellent", "Good", "Average", "Needs Renovation"]),
                )
            )
            count += 1
    session.flush()
    print(f"Created {count} properties")


def _seed_sales(session):
    if session.query(PropertySale).count() > 0:
        return
    properties = session.query(Property).all()
    for prop in properties:
        for year_offset in range(5):
            # Not every property changes hands every year. Turnover rises toward
            # the present so yearly sales volume varies with a realistic upward
            # trend instead of being identical every year. year_offset 0 = most
            # recent year, 4 = five years ago.
            sale_probability = 0.40 + (4 - year_offset) * 0.08
            if random.random() > sale_probability:
                continue
            sale_date = date.today() - timedelta(
                days=365 * (year_offset + 1) + random.randint(0, 180)
            )
            area = float(prop.floor_area_sq_m or 100)
            base_price_per_sqm = random.uniform(15000, 45000)
            price = int(
                base_price_per_sqm * area * (1 + year_offset * -0.05 + random.uniform(-0.1, 0.1))
            )
            session.add(
                PropertySale(
                    property_id=prop.id,
                    sale_date=sale_date,
                    sale_price=price,
                    source="deeds_office",
                )
            )
    session.flush()
    print("Created property sales")


def _seed_valuations(session):
    if session.query(PropertyValuation).count() > 0:
        return
    properties = session.query(Property).all()
    for prop in properties:
        for year in [2022, 2023, 2024]:
            erf = float(prop.erf_size_sq_m or 300)
            area = float(prop.floor_area_sq_m or 100)
            value = int(erf * random.uniform(800, 2000) + area * random.uniform(10000, 30000))
            session.add(
                PropertyValuation(
                    property_id=prop.id,
                    valuation_date=date(year, 3, 1),
                    market_value=value,
                    source="municipal_valuation",
                    roll_year=year,
                )
            )
    session.flush()
    print("Created property valuations")


def _seed_rentals(session):
    if session.query(RentalListing).count() > 0:
        return
    properties = session.query(Property).all()
    for prop in random.sample(properties, min(30, len(properties))):
        rent = int(float(prop.floor_area_sq_m or 100) * random.uniform(80, 200))
        session.add(
            RentalListing(
                property_id=prop.id,
                monthly_rent=rent,
                listing_date=date.today() - timedelta(days=random.randint(0, 180)),
                source="property24",
                is_active=random.random() > 0.3,
            )
        )
    session.flush()
    print("Created rental listings")


def _seed_amenities(session):
    if session.query(Amenity).count() > 0:
        return
    suburbs = session.query(Suburb).all()
    count = 0
    for suburb in suburbs:
        base_lat, base_lon = _suburb_coords(suburb.code)
        for amenity_type, category in AMENITY_TYPES:
            for _ in range(random.randint(1, 3)):
                lat = base_lat + random.uniform(-0.01, 0.01)
                lon = base_lon + random.uniform(-0.01, 0.01)
                session.add(
                    Amenity(
                        osm_id=random.randint(1000000000, 9999999999),
                        amenity_type=amenity_type,
                        name=f"{amenity_type.title()} {suburb.name[:10]}",
                        latitude=lat,
                        longitude=lon,
                        location=f"SRID=4326;POINT({lon} {lat})",
                        suburb_code=suburb.code,
                        category=category,
                    )
                )
                count += 1
    session.flush()
    print(f"Created {count} amenities")


def _seed_roads(session):
    if session.query(Road).count() > 0:
        return
    suburbs = session.query(Suburb).all()
    count = 0
    for suburb in suburbs:
        base_lat, base_lon = _suburb_coords(suburb.code)
        for _ in range(5):
            osm_id = random.randint(1000000000, 9999999999)
            road_name = f"{['Main', 'Oak', 'Pine', 'Elm', 'Cedar'][_]} Road"
            start_lat = base_lat + random.uniform(-0.02, 0.02)
            start_lon = base_lon + random.uniform(-0.02, 0.02)
            end_lat = start_lat + random.uniform(-0.01, 0.01)
            end_lon = start_lon + random.uniform(-0.01, 0.01)
            session.add(
                Road(
                    osm_id=osm_id,
                    name=road_name,
                    road_type=random.choice(ROAD_TYPES),
                    geometry=f"SRID=4326;LINESTRING({start_lon} {start_lat},{end_lon} {end_lat})",
                    surface=random.choice(["paved", "asphalt", "gravel", "unpaved"]),
                    speed_limit=random.choice([30, 40, 60, 80]),
                )
            )
            count += 1
    session.flush()
    print(f"Created {count} roads")


def _seed_transport(session):
    if session.query(PublicTransportStop).count() > 0:
        return
    suburbs = session.query(Suburb).all()
    count = 0
    for suburb in suburbs:
        base_lat, base_lon = _suburb_coords(suburb.code)
        for _ in range(3):
            lat = base_lat + random.uniform(-0.01, 0.01)
            lon = base_lon + random.uniform(-0.01, 0.01)
            session.add(
                PublicTransportStop(
                    osm_id=random.randint(1000000000, 9999999999),
                    name=f"{suburb.name[:10]} Stop",
                    stop_type=random.choice(TRANSPORT_TYPES),
                    latitude=lat,
                    longitude=lon,
                    location=f"SRID=4326;POINT({lon} {lat})",
                    suburb_code=suburb.code,
                )
            )
            count += 1
    session.flush()
    print(f"Created {count} transport stops")


def _seed_crime(session):
    if session.query(CrimeRecord).count() > 0:
        return
    suburbs = session.query(Suburb).all()
    police_stations = [
        "Cape Town Central",
        "Sea Point",
        "Claremont",
        "Rondebosch",
        "Camps Bay",
        "Woodstock",
        "Mowbray",
        "Wynberg",
    ]
    count = 0
    for suburb in suburbs:
        station = random.choice(police_stations)
        for category in CRIME_CATEGORIES:
            for year in [2022, 2023, 2024]:
                base_count = 50 if category in ["theft", "burglary"] else 20
                incidents = max(
                    1, int(base_count * (suburb.crime_index or 30) / 30 * random.uniform(0.5, 1.5))
                )
                session.add(
                    CrimeRecord(
                        police_station=station,
                        crime_category=category,
                        incident_count=incidents,
                        year=year,
                        quarter=random.randint(1, 4),
                        suburb_code=suburb.code,
                    )
                )
                count += 1
    session.flush()
    print(f"Created {count} crime records")


def _seed_economics(session):
    if session.query(EconomicIndicator).count() > 0:
        return
    for code, name, value, freq, source in ECONOMIC_INDICATORS:
        # Create monthly values for the past 24 months
        months_back = 12 if freq == "monthly" else 8
        for i in range(months_back):
            d = date.today() - timedelta(days=30 * i)
            session.add(
                EconomicIndicator(
                    indicator_code=code,
                    indicator_name=name,
                    value=round(value + random.uniform(-0.5, 0.5), 2),
                    date=d,
                    frequency=freq,
                    source=source,
                )
            )
    session.flush()
    print("Created economic indicators")


def _seed_census(session):
    if session.query(CensusData).count() > 0:
        return
    suburbs = session.query(Suburb).all()
    for suburb in suburbs:
        session.add(
            CensusData(
                ward_code=f"19100{random.randint(1, 99):03d}",
                suburb_code=suburb.code,
                municipality_code="CPT",
                province_code="WC",
                total_population=suburb.population,
                household_count=int((suburb.population or 1000) / 2.6),
                population_density=random.uniform(1000, 8000),
                median_age=random.uniform(28, 42),
                female_pct=random.uniform(48, 52),
                male_pct=random.uniform(48, 52),
                employed_pct=random.uniform(55, 85),
                unemployed_pct=random.uniform(5, 25),
                matric_pct=random.uniform(25, 45),
                higher_edu_pct=random.uniform(15, 40),
                formal_dwelling_pct=random.uniform(70, 99),
                avg_household_income=random.uniform(50000, 300000),
                median_household_income=random.uniform(30000, 200000),
                census_year=2022,
                source="StatsSA Census 2022",
            )
        )
    session.flush()
    print("Created census data")


def _seed_user(session):
    if session.query(User).count() > 0:
        return
    import bcrypt

    password = "password123"
    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    session.add(
        User(
            email="admin@propertycortex.dev",
            display_name="Admin User",
            password_hash=password_hash,
            is_superuser=True,
        )
    )
    session.flush()
    print("Created test user (admin@propertycortex.dev / password123)")


def _suburb_coords(code):
    for s in SUBURBS:
        if s["code"] == code:
            return s["lat"], s["lon"]
    return -33.92, 18.42


if __name__ == "__main__":
    seed_database()
