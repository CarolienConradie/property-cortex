from datetime import datetime, timedelta

from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.geography import Suburb, SuburbWindScore, WeatherRecord
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, literal_column
from sqlalchemy.orm import Session

router = APIRouter()

MONTH_EXPR = func.to_char(WeatherRecord.recorded_at, literal_column("'YYYY-MM'"))


def _wind_score_payload(score: SuburbWindScore | None) -> dict | None:
    if score is None:
        return None
    return {
        "mean_wind_speed_100m": score.mean_wind_speed_100m,
        "windiness_score": score.windiness_score,
        "dominant_direction_deg": score.dominant_direction_deg,
        "peak_wind_month": score.peak_wind_month,
        "windy_months": (score.windy_months.split(",") if score.windy_months else []),
        "source": score.source,
    }


def _weather_payload(record: WeatherRecord | None) -> dict | None:
    if record is None:
        return None
    return {
        "recorded_at": record.recorded_at.date().isoformat(),
        "temp_max_c": record.temp_max_c,
        "temp_min_c": record.temp_min_c,
        "temp_mean_c": record.temp_mean_c,
        "wind_speed_max_kmh": record.wind_speed_max_kmh,
        "wind_gust_max_kmh": record.wind_gust_max_kmh,
        "wind_direction_deg": record.wind_direction_deg,
        "precipitation_mm": record.precipitation_mm,
        "weather_code": record.weather_code,
        "source": record.source,
    }


@router.get("")
async def get_weather_overview(db: Session = Depends(get_db)):
    suburbs = db.query(Suburb).order_by(Suburb.name).all()
    result = []
    for s in suburbs:
        score = db.query(SuburbWindScore).filter(SuburbWindScore.suburb_code == s.code).first()
        latest = (
            db.query(WeatherRecord)
            .filter(WeatherRecord.suburb_code == s.code)
            .order_by(WeatherRecord.recorded_at.desc())
            .first()
        )
        result.append(
            {
                "suburb": {"code": s.code, "name": s.name},
                "wind_score": _wind_score_payload(score),
                "current": _weather_payload(latest),
            }
        )
    return {"suburbs": result}


@router.get("/{suburb_code}")
async def get_suburb_weather(
    suburb_code: str,
    days: int = Query(30, ge=1, le=120),
    db: Session = Depends(get_db),
):
    suburb = db.query(Suburb).filter(Suburb.code == suburb_code).first()
    if not suburb:
        return {"error": "Suburb not found"}, 404

    score = db.query(SuburbWindScore).filter(SuburbWindScore.suburb_code == suburb_code).first()
    latest = (
        db.query(WeatherRecord)
        .filter(WeatherRecord.suburb_code == suburb_code)
        .order_by(WeatherRecord.recorded_at.desc())
        .first()
    )
    history = (
        db.query(WeatherRecord)
        .filter(WeatherRecord.suburb_code == suburb_code)
        .order_by(WeatherRecord.recorded_at.desc())
        .limit(days)
        .all()
    )

    monthly = (
        db.query(
            MONTH_EXPR.label("month"),
            func.avg(WeatherRecord.temp_mean_c).label("avg_temp_c"),
            func.avg(WeatherRecord.wind_speed_max_kmh).label("avg_wind_kmh"),
            func.sum(WeatherRecord.precipitation_mm).label("total_precip_mm"),
        )
        .filter(
            WeatherRecord.suburb_code == suburb_code,
            WeatherRecord.recorded_at >= (datetime.now() - timedelta(days=365 * 2)),
        )
        .group_by(MONTH_EXPR)
        .order_by(MONTH_EXPR)
        .all()
    )

    return {
        "suburb": {"code": suburb.code, "name": suburb.name},
        "wind_score": _wind_score_payload(score),
        "current": _weather_payload(latest),
        "history": [_weather_payload(r) for r in history],
        "monthly": [
            {
                "month": m[0],
                "avg_temp_c": round(float(m[1]), 1) if m[1] is not None else None,
                "avg_wind_kmh": round(float(m[2]), 1) if m[2] is not None else None,
                "total_precip_mm": round(float(m[3]), 1) if m[3] is not None else None,
            }
            for m in monthly
        ],
    }
