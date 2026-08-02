"""Load weather (Open-Meteo) and wind (WASA) data for tracked suburbs.

- Open-Meteo: backfills ~2 years of daily weather per suburb (temperature,
  wind speed/gusts/direction, precipitation) from the ERA5 reanalysis archive.
- WASA: samples the WASA3 high-resolution wind resource map (mean wind speed
  @ 100 m, 250 m grid, Western Cape) at each suburb centroid to produce a
  long-term "windiness" score.

The WASA raster is downloaded once from the CSIR WASA portal and cached in
data/raw. Open-Meteo requires no API key.

Run from repo root:
    ./.venv/bin/python scripts/load_weather.py [--years 2]
"""

import argparse
import logging
import math
import re
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
from pyproj import Transformer
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "backend"))

from app.infrastructure.db.base import SessionLocal  # noqa: E402
from app.infrastructure.db.models.geography import SuburbWindScore, WeatherRecord  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

DATABASE_URL = "postgresql+psycopg://property_cortex:property_cortex@localhost:5432/property_cortex"
WASA_DIR = ROOT / "data" / "raw"
WASA_ASC = WASA_DIR / "ZA_WC_250_MeanSpeed100m_20201205.asc"
WASA_ZIP = WASA_DIR / "ZA_WC_250_MeanSpeed100m_20201205.zip"
WASA_DIRECT_URL = (
    "https://wasadata2.csir.co.za/wasa-data/grids/ZA_WC_250_MeanSpeed100m_20201205.zip"
)
WASA_NODATA = 1.70141e38
OPENMETEO_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
WASA_SOURCE = "WASA3 250m wind resource map (2020), CSIR/DTU"
METEO_SOURCE = "Open-Meteo ERA5 daily"

MONTH_NAMES = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]


def download_wasa() -> None:
    WASA_DIR.mkdir(parents=True, exist_ok=True)
    if WASA_ASC.exists():
        logger.info("WASA raster already cached at %s", WASA_ASC)
        return
    logger.info("Downloading WASA Western Cape wind map (~106 MB, first time only)")
    with httpx.Client(follow_redirects=True, timeout=600) as client:
        resp = client.post(
            "https://wasadata.csir.co.za/wasa1/WASAData",
            data={
                "pfname32": "ZA_WC_250_MeanSpeed100m_20201205.zip",
                "pscreen": "downloads",
                "pversion": "resource2021",
                "paction": "Go!",
                "pemail": "research@propertycortex.dev",
            },
        )
        resp.raise_for_status()
        match = re.search(r'href="([^"]*ZA_WC_250_MeanSpeed100m_20201205\.zip)"', resp.text)
        if not match:
            raise RuntimeError("Could not locate WASA download link from portal response")
        zip_url = match.group(1)
        logger.info("Fetching %s", zip_url)
        zip_resp = client.get(zip_url)
        zip_resp.raise_for_status()
        WASA_ZIP.write_bytes(zip_resp.content)
    import zipfile

    with zipfile.ZipFile(WASA_ZIP) as zf:
        zf.extractall(WASA_DIR)
    logger.info("WASA raster ready: %s", WASA_ASC)


def load_wasa_grid() -> tuple[dict, list[float]]:
    header = {}
    with WASA_ASC.open() as f:
        for _ in range(6):
            k, v = f.readline().split()
            header[k] = v
    ncols = int(header["ncols"])
    nrows = int(header["nrows"])
    xll = float(header["xllcorner"])
    yll = float(header["yllcorner"])
    cs = float(header["cellsize"])
    values: list[float] = []
    with WASA_ASC.open() as f:
        for _ in range(6):
            f.readline()
        for line in f:
            values.extend(float(x) for x in line.split())
    meta = {
        "ncols": ncols,
        "nrows": nrows,
        "xll": xll,
        "yll": yll,
        "cs": cs,
        "ymax": yll + nrows * cs,
    }
    return meta, values


def sample_wind(
    lat: float, lon: float, transformer: Transformer, meta: dict, values: list[float]
) -> float | None:
    ncols, nrows, xll, cs, ymax = (
        meta["ncols"],
        meta["nrows"],
        meta["xll"],
        meta["cs"],
        meta["ymax"],
    )
    x, y = transformer.transform(lon, lat)
    col = int((x - xll) // cs)
    row = int((ymax - y) // cs)
    for radius in range(0, 40):
        for dr in range(-radius, radius + 1):
            for dc in range(-radius, radius + 1):
                if max(abs(dr), abs(dc)) != radius:
                    continue
                r, c = row + dr, col + dc
                if 0 <= r < nrows and 0 <= c < ncols:
                    v = values[r * ncols + c]
                    if v < WASA_NODATA:
                        return v
    return None


def windiness_score(u100: float) -> int:
    score = (u100 - 2.0) / (10.0 - 2.0) * 100.0
    return int(max(0, min(100, round(score))))


def circular_mean(degrees: list[float]) -> float | None:
    if not degrees:
        return None
    s = sum(math.sin(math.radians(d)) for d in degrees)
    c = sum(math.cos(math.radians(d)) for d in degrees)
    return (math.degrees(math.atan2(s, c)) + 360) % 360


def fetch_meteo(lat: float, lon: float, start: date, end: date) -> dict:
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": (
            "temperature_2m_max,temperature_2m_min,temperature_2m_mean,"
            "wind_speed_10m_max,wind_gusts_10m_max,wind_direction_10m_dominant,precipitation_sum"
        ),
        "timezone": "Africa/Johannesburg",
    }
    resp = httpx.get(OPENMETEO_ARCHIVE, params=params, timeout=60)
    resp.raise_for_status()
    return resp.json()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", type=int, default=2, help="Years of history to backfill")
    args = parser.parse_args()

    download_wasa()
    meta, values = load_wasa_grid()
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:32734", always_xy=True)

    db = SessionLocal()
    suburbs = db.execute(
        text("SELECT code, name, latitude, longitude FROM suburbs ORDER BY code")
    ).fetchall()

    end = date.today() - timedelta(days=5)
    start = end - timedelta(days=365 * args.years)

    wind_scores: dict[str, dict] = {}
    weather_count = 0

    for code, name, lat, lon in suburbs:
        if lat is None or lon is None:
            logger.warning("%s (%s): no centroid, skipping", code, name)
            continue

        u100 = sample_wind(float(lat), float(lon), transformer, meta, values)
        if u100 is None:
            logger.warning("%s (%s): no WASA wind cell found", code, name)

        meteo = fetch_meteo(float(lat), float(lon), start, end)
        daily = meteo.get("daily", {})
        times = daily.get("time", [])
        records = []
        for i, t in enumerate(times):
            records.append(
                {
                    "suburb_code": code,
                    "recorded_at": datetime.strptime(t, "%Y-%m-%d").replace(tzinfo=UTC),
                    "temp_max_c": daily.get("temperature_2m_max", [None] * len(times))[i],
                    "temp_min_c": daily.get("temperature_2m_min", [None] * len(times))[i],
                    "temp_mean_c": daily.get("temperature_2m_mean", [None] * len(times))[i],
                    "wind_speed_max_kmh": daily.get("wind_speed_10m_max", [None] * len(times))[i],
                    "wind_gust_max_kmh": daily.get("wind_gusts_10m_max", [None] * len(times))[i],
                    "wind_direction_deg": daily.get(
                        "wind_direction_10m_dominant", [None] * len(times)
                    )[i],
                    "precipitation_mm": daily.get("precipitation_sum", [None] * len(times))[i],
                    "source": METEO_SOURCE,
                }
            )
            weather_count += 1

        if records:
            stmt = pg_insert(WeatherRecord).values(records)
            stmt = stmt.on_conflict_do_update(
                index_elements=["suburb_code", "recorded_at", "source"],
                set_={
                    "temp_max_c": stmt.excluded.temp_max_c,
                    "temp_min_c": stmt.excluded.temp_min_c,
                    "temp_mean_c": stmt.excluded.temp_mean_c,
                    "wind_speed_max_kmh": stmt.excluded.wind_speed_max_kmh,
                    "wind_gust_max_kmh": stmt.excluded.wind_gust_max_kmh,
                    "wind_direction_deg": stmt.excluded.wind_direction_deg,
                    "precipitation_mm": stmt.excluded.precipitation_mm,
                    "weather_code": stmt.excluded.weather_code,
                },
            )
            db.execute(stmt)

        directions = [d for d in daily.get("wind_direction_10m_dominant", []) if d is not None]
        winds = [
            (t, daily.get("wind_speed_10m_max", [None] * len(times))[i])
            for i, t in enumerate(times)
        ]
        winds = [(datetime.strptime(t, "%Y-%m-%d").month, w) for t, w in winds if w is not None]
        monthly = {m: [] for m in range(1, 13)}
        for m, w in winds:
            monthly[m].append(w)
        monthly_mean = {m: sum(v) / len(v) for m, v in monthly.items() if v}
        if monthly_mean:
            peak_month = max(monthly_mean, key=monthly_mean.get)
            overall_mean = sum(monthly_mean.values()) / len(monthly_mean)
            windy = [
                MONTH_NAMES[m - 1] for m, v in monthly_mean.items() if v >= overall_mean * 0.95
            ]
        else:
            peak_month, windy = None, []

        wind_scores[code] = {
            "mean_wind_speed_100m": u100,
            "windiness_score": windiness_score(u100) if u100 is not None else None,
            "dominant_direction_deg": circular_mean(directions),
            "peak_wind_month": MONTH_NAMES[peak_month - 1] if peak_month else None,
            "windy_months": ",".join(windy) or None,
        }
        logger.info(
            "%s (%s): u100=%.2f m/s, score=%s, peak=%s, windy=%s",
            code,
            name,
            u100 if u100 is not None else -1,
            wind_scores[code]["windiness_score"],
            wind_scores[code]["peak_wind_month"],
            wind_scores[code]["windy_months"],
        )

    for code, w in wind_scores.items():
        existing = db.query(SuburbWindScore).filter(SuburbWindScore.suburb_code == code).first()
        if existing:
            for field, value in w.items():
                setattr(existing, field, value)
            existing.source = WASA_SOURCE
        else:
            db.add(SuburbWindScore(suburb_code=code, source=WASA_SOURCE, **w))

    db.commit()
    total = len(wind_scores)
    logger.info(
        f"Done: {weather_count} weather records upserted across {total} suburbs; "
        f"{total} wind scores stored."
    )
    db.close()


if __name__ == "__main__":
    main()
