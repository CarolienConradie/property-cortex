from app.api.v1.auth.dependencies import require_superuser
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.auth import User
from app.infrastructure.pipelines.orchestrator import orchestrator
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

router = APIRouter()


@router.get("/stats")
async def get_admin_stats(
    db: Session = Depends(get_db),
    _: User = Depends(require_superuser),
):
    from app.infrastructure.db.models.amenity import Amenity
    from app.infrastructure.db.models.analytics import (
        CrimeRecord,
        EconomicIndicator,
        MLPrediction,
    )
    from app.infrastructure.db.models.geography import Suburb
    from app.infrastructure.db.models.property import (
        Property,
        PropertySale,
        PropertyValuation,
    )
    from sqlalchemy import func

    def status(table) -> str:
        return "loaded" if db.query(func.count(table)).scalar() else "pending"

    return {
        "total_properties": db.query(func.count(Property.id)).scalar(),
        "total_suburbs": db.query(func.count(Suburb.code)).scalar(),
        "total_sales": db.query(func.count(PropertySale.id)).scalar(),
        "total_predictions": db.query(func.count(MLPrediction.id)).scalar(),
        "etl_status": {
            "valuation_rolls": (
                "unavailable"
                if db.query(func.count(PropertyValuation.id)).scalar() == 0
                else "loaded"
            ),
            "osm_data": status(Amenity.id),
            "crime_stats": status(CrimeRecord.id),
            "economic_data": status(EconomicIndicator.id),
        },
    }


@router.get("/pipelines")
async def list_pipelines(
    _: User = Depends(require_superuser),
):
    return {
        "available": list(orchestrator.pipelines.keys()),
        "recent_runs": orchestrator.get_history(limit=10),
    }


@router.get("/quality")
async def get_quality_summary(
    db: Session = Depends(get_db),
    _: User = Depends(require_superuser),
):
    from app.infrastructure.db.models.data_quality import DataQualityRun
    from sqlalchemy import desc, func

    total_runs = db.query(func.count(DataQualityRun.id)).scalar()
    passed = (
        db.query(func.count(DataQualityRun.id)).filter(DataQualityRun.status == "passed").scalar()
    )
    failed = (
        db.query(func.count(DataQualityRun.id)).filter(DataQualityRun.status == "failed").scalar()
    )
    latest = db.query(DataQualityRun).order_by(desc(DataQualityRun.created_at)).limit(5).all()

    suite_stats = (
        db.query(
            DataQualityRun.suite_name,
            func.count(DataQualityRun.id).label("total"),
            func.avg(DataQualityRun.success_percent).label("avg_success"),
        )
        .group_by(DataQualityRun.suite_name)
        .all()
    )

    return {
        "total_runs": total_runs or 0,
        "passed_runs": passed or 0,
        "failed_runs": failed or 0,
        "latest_runs": [
            {
                "suite_name": r.suite_name,
                "status": r.status,
                "success_percent": round(r.success_percent, 2),
                "created_at": r.created_at.isoformat(),
            }
            for r in latest
        ],
        "suite_stats": [
            {
                "suite_name": s.suite_name,
                "total_runs": s.total,
                "avg_success_rate": round(float(s.avg_success or 100), 2),
            }
            for s in suite_stats
        ],
    }


@router.get("/models")
async def list_registered_models(
    db: Session = Depends(get_db),
    _: User = Depends(require_superuser),
):
    """Registered ML models: live prediction stats + on-disk artifact metrics."""
    import json
    from datetime import UTC, datetime

    from app.infrastructure.db.models.analytics import MLPrediction
    from app.infrastructure.ml.serving.prediction_service import PredictionService
    from sqlalchemy import func

    stats = {
        r.model_name: r
        for r in db.query(
            MLPrediction.model_name,
            MLPrediction.model_version,
            MLPrediction.prediction_type,
            func.count(MLPrediction.id).label("prediction_count"),
            func.avg(MLPrediction.confidence_level).label("avg_confidence"),
            func.max(MLPrediction.prediction_date).label("last_run"),
        )
        .group_by(MLPrediction.model_name, MLPrediction.model_version, MLPrediction.prediction_type)
        .all()
    }

    models_dir = PredictionService._resolve_models_dir()
    models = []
    for meta_path in sorted(models_dir.glob("*_metadata.json")):
        name = meta_path.name.replace("_metadata.json", "")
        try:
            meta = json.loads(meta_path.read_text())
        except Exception:
            meta = {}
        artifact = models_dir / f"{name}.pkl"
        row = stats.get(name)
        ens = (meta.get("metrics") or {}).get("ensemble") or {}
        models.append(
            {
                "name": name,
                "type": row.prediction_type if row else "valuation",
                "version": meta.get("model_version") or (row.model_version if row else None),
                "trained_at": meta.get("trained_at"),
                "features": len(meta.get("feature_names", [])),
                "prediction_count": row.prediction_count if row else 0,
                "avg_confidence": (
                    round(float(row.avg_confidence), 2) if row and row.avg_confidence else None
                ),
                "last_run": row.last_run.isoformat() if row and row.last_run else None,
                "metrics": (
                    {
                        "r2": ens.get("r2"),
                        "mae": ens.get("mae"),
                        "rmse": ens.get("rmse"),
                        "mape": ens.get("mape"),
                    }
                    if ens
                    else None
                ),
                "artifact_bytes": artifact.stat().st_size if artifact.exists() else None,
            }
        )

    return {"models": models, "checked_at": datetime.now(UTC).isoformat()}


@router.get("/data-sources")
async def list_data_sources(
    db: Session = Depends(get_db),
    _: User = Depends(require_superuser),
):
    """Live status of each ingested dataset: provider, record count, freshness."""
    from app.infrastructure.db.models.amenity import Amenity
    from app.infrastructure.db.models.analytics import (
        CensusData,
        CrimeRecord,
        EconomicIndicator,
    )
    from app.infrastructure.db.models.geography import FireRiskZone, FloodZone, Suburb
    from app.infrastructure.db.models.property import Property, PropertySale
    from sqlalchemy import func, text

    def count(model) -> int:
        return db.query(func.count()).select_from(model).scalar() or 0

    def latest(table: str) -> str | None:
        try:
            ts = db.execute(text(f"SELECT max(created_at) FROM {table}")).scalar()
            return ts.isoformat() if ts else None
        except Exception:
            return None

    specs = [
        ("Properties", "Seed · Deeds Office", Property, "properties"),
        ("Suburbs", "Seed · Municipal", Suburb, "suburbs"),
        ("Property Sales", "Seed · Deeds Office", PropertySale, "property_sales"),
        ("Amenities", "OpenStreetMap", Amenity, "amenities"),
        ("Crime Records", "SAPS", CrimeRecord, "crime_records"),
        ("Economic Indicators", "SARB", EconomicIndicator, "economic_indicators"),
        ("Census 2022", "Stats SA", CensusData, "census_data"),
        ("Flood Zones", "City of Cape Town", FloodZone, "flood_zones"),
        ("Fire Risk Zones", "OpenStreetMap", FireRiskZone, "fire_risk_zones"),
    ]
    sources = []
    for label, provider, model, table in specs:
        n = count(model)
        sources.append(
            {
                "name": label,
                "provider": provider,
                "table": table,
                "records": n,
                "status": "active" if n > 0 else "empty",
                "last_updated": latest(table),
            }
        )

    # weather & wind and the RAG index live in tables without ORM models handy here
    for label, provider, table in [
        ("Weather & Wind", "Open-Meteo · WASA", "weather_records"),
        ("RAG Index", "Derived embeddings", "document_embeddings"),
    ]:
        n = db.execute(text(f"SELECT count(*) FROM {table}")).scalar() or 0
        sources.append(
            {
                "name": label,
                "provider": provider,
                "table": table,
                "records": n,
                "status": "active" if n > 0 else "empty",
                "last_updated": latest(table),
            }
        )

    sources.sort(key=lambda s: s["records"], reverse=True)
    return {"sources": sources}


@router.get("/logs")
async def get_system_logs(
    limit: int = 40,
    db: Session = Depends(get_db),
    _: User = Depends(require_superuser),
):
    """A recent-activity feed synthesised from timestamped events in the DB."""
    from app.infrastructure.db.models.analytics import MLPrediction
    from app.infrastructure.db.models.data_quality import DataQualityRun
    from sqlalchemy import desc

    events: list[dict] = []

    for r in db.query(DataQualityRun).order_by(desc(DataQualityRun.created_at)).limit(limit).all():
        passed = r.status == "passed"
        events.append(
            {
                "timestamp": r.created_at.isoformat(),
                "level": "success" if passed else "warning",
                "category": "data-quality",
                "message": (
                    f"Suite '{r.suite_name}' {r.status} "
                    f"({r.success_percent:.0f}% of expectations)"
                ),
            }
        )

    for r in db.query(MLPrediction).order_by(desc(MLPrediction.created_at)).limit(limit).all():
        events.append(
            {
                "timestamp": r.created_at.isoformat(),
                "level": "info",
                "category": "ml",
                "message": (
                    f"{r.model_name} predicted "
                    f"R{float(r.prediction_value):,.0f} ({r.prediction_type})"
                ),
            }
        )

    events.sort(key=lambda e: e["timestamp"], reverse=True)
    return {"events": events[:limit]}


@router.post("/etl/trigger/{pipeline_name}")
async def trigger_etl_pipeline(
    pipeline_name: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_superuser),
):
    if pipeline_name == "all":
        results = orchestrator.run_all()
        return {
            "pipeline": "all",
            "status": "completed",
            "results": {k: v.to_dict() for k, v in results.items()},
        }
    if pipeline_name not in orchestrator.pipelines:
        valid = list(orchestrator.pipelines.keys()) + ["all"]
        raise HTTPException(status_code=400, detail=f"Invalid pipeline. Valid: {valid}")
    result = orchestrator.run(pipeline_name)
    return {
        "pipeline": pipeline_name,
        "status": "completed" if result.success else "failed",
        "result": result.to_dict(),
    }
