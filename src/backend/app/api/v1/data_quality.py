from app.api.v1.auth.dependencies import require_user
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.auth import User
from app.infrastructure.db.models.data_quality import DataQualityExpectationResult, DataQualityRun
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

router = APIRouter()


@router.get("/runs")
async def list_quality_runs(
    limit: int = Query(20, ge=1, le=100),
    suite: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    query = db.query(DataQualityRun)
    if suite:
        query = query.filter(DataQualityRun.suite_name == suite)
    if status:
        query = query.filter(DataQualityRun.status == status)
    runs = query.order_by(desc(DataQualityRun.created_at)).limit(limit).all()

    return [
        {
            "id": str(r.id),
            "suite_name": r.suite_name,
            "pipeline_name": r.pipeline_name,
            "status": r.status,
            "total_expectations": r.total_expectations,
            "successful": r.successful_expectations,
            "failed": r.failed_expectations,
            "success_percent": round(r.success_percent, 2),
            "run_started_at": r.run_started_at.isoformat(),
            "run_completed_at": r.run_completed_at.isoformat() if r.run_completed_at else None,
            "batch_id": r.batch_id,
            "created_at": r.created_at.isoformat(),
        }
        for r in runs
    ]


@router.get("/runs/{run_id}")
async def get_quality_run(
    run_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    run = db.query(DataQualityRun).filter(DataQualityRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Quality run not found")

    expectations = (
        db.query(DataQualityExpectationResult)
        .filter(DataQualityExpectationResult.run_id == run.id)
        .all()
    )

    return {
        "id": str(run.id),
        "suite_name": run.suite_name,
        "pipeline_name": run.pipeline_name,
        "status": run.status,
        "total_expectations": run.total_expectations,
        "successful": run.successful_expectations,
        "failed": run.failed_expectations,
        "success_percent": round(run.success_percent, 2),
        "run_started_at": run.run_started_at.isoformat(),
        "run_completed_at": run.run_completed_at.isoformat() if run.run_completed_at else None,
        "batch_id": run.batch_id,
        "meta": run.meta,
        "created_at": run.created_at.isoformat(),
        "expectations": [
            {
                "id": str(e.id),
                "expectation_type": e.expectation_type,
                "column": e.column,
                "success": e.success,
                "unexpected_count": e.unexpected_count,
                "unexpected_percent": e.unexpected_percent,
                "partial_unexpected_list": e.partial_unexpected_list,
                "kwargs": e.kwargs,
                "result": e.result,
            }
            for e in expectations
        ],
    }


@router.get("/summary")
async def get_quality_summary(
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    total_runs = db.query(func.count(DataQualityRun.id)).scalar()
    passed_runs = (
        db.query(func.count(DataQualityRun.id)).filter(DataQualityRun.status == "passed").scalar()
    )
    failed_runs = (
        db.query(func.count(DataQualityRun.id)).filter(DataQualityRun.status == "failed").scalar()
    )

    # Expectation-level quality: share of all individual expectations that passed
    # (a run is marked "failed" if ANY expectation fails, so the run pass-rate
    # understates data quality; this reflects it faithfully).
    exp_totals = db.query(
        func.sum(DataQualityRun.successful_expectations),
        func.sum(DataQualityRun.total_expectations),
    ).first()
    passed_expectations = exp_totals[0] or 0
    total_expectations = exp_totals[1] or 0

    latest_runs = db.query(DataQualityRun).order_by(desc(DataQualityRun.created_at)).limit(5).all()

    suite_stats = (
        db.query(
            DataQualityRun.suite_name,
            func.count(DataQualityRun.id).label("total"),
            func.sum(DataQualityRun.successful_expectations).label("total_passed"),
            func.sum(DataQualityRun.failed_expectations).label("total_failed"),
            func.avg(DataQualityRun.success_percent).label("avg_success"),
        )
        .group_by(DataQualityRun.suite_name)
        .all()
    )

    return {
        "total_runs": total_runs or 0,
        "passed_runs": passed_runs or 0,
        "failed_runs": failed_runs or 0,
        "overall_success_rate": (
            round(100 * passed_expectations / total_expectations, 2)
            if total_expectations
            else 100.0
        ),
        "passed_expectations": passed_expectations,
        "total_expectations": total_expectations,
        "recent_runs": [
            {
                "id": str(r.id),
                "suite_name": r.suite_name,
                "status": r.status,
                "success_percent": round(r.success_percent, 2),
                "created_at": r.created_at.isoformat(),
            }
            for r in latest_runs
        ],
        "suite_stats": [
            {
                "suite_name": s.suite_name,
                "total_runs": s.total,
                "total_passed": s.total_passed or 0,
                "total_failed": s.total_failed or 0,
                "avg_success_rate": round(float(s.avg_success or 100), 2),
            }
            for s in suite_stats
        ],
    }


@router.get("/suites")
async def list_suites(
    _: User = Depends(require_user),
):
    from app.infrastructure.quality.suites import SUITE_REGISTRY

    return {"suites": list(SUITE_REGISTRY.keys())}


@router.post("/validate/{suite_name}")
async def trigger_validation(
    suite_name: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_user),
):
    from app.infrastructure.pipelines.data_quality import SUITE_TO_QUERY, SUITE_TO_TABLE
    from app.infrastructure.quality.checker import DataQualityChecker
    from app.infrastructure.quality.suites import SUITE_REGISTRY

    if suite_name not in SUITE_REGISTRY:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown suite: {suite_name}. Available: {list(SUITE_REGISTRY.keys())}",
        )

    if suite_name in SUITE_TO_QUERY:
        query = SUITE_TO_QUERY[suite_name]
    elif suite_name in SUITE_TO_TABLE:
        table = SUITE_TO_TABLE[suite_name]
        query = f"SELECT * FROM {table} ORDER BY created_at DESC LIMIT 10000"
    else:
        raise HTTPException(status_code=400, detail=f"No table configured for suite: {suite_name}")

    import pandas as pd

    try:
        df = pd.read_sql(query, db.bind)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to extract data: {e}") from e

    if df.empty:
        return {
            "suite_name": suite_name,
            "status": "skipped",
            "detail": "No data found to validate",
        }

    checker = DataQualityChecker(db=db)
    result = checker.validate_dataframe(
        df=df,
        suite_name=suite_name,
        pipeline_name="manual",
        meta={"row_count": len(df), "trigger": "api"},
    )

    return result
