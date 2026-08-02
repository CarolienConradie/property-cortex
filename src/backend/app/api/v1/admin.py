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
