import logging

from app.api.v1.auth.dependencies import require_superuser
from app.infrastructure.db.base import get_db
from app.infrastructure.db.models.auth import User
from app.infrastructure.pipelines.orchestrator import orchestrator
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/stats")
async def get_admin_stats(
    db: Session = Depends(get_db),
    _: User = Depends(require_superuser),
):
    """
    What is actually in the database.

    This used to report total_suburbs, total_sales and total_predictions
    alongside a crime and economic ETL status. Every one of those read a table
    holding zero rows, so the panel showed one real number beside four zeros
    formatted to look like statistics. Counting only what exists is more useful
    and considerably more honest.
    """
    from app.infrastructure.db.models.amenity import Amenity
    from app.infrastructure.db.models.property import Property, PropertyValuation
    from sqlalchemy import func

    by_country = dict(
        db.query(Property.country_code, func.count(Property.id))
        .group_by(Property.country_code)
        .all()
    )
    return {
        "total_properties": db.query(func.count(Property.id)).scalar(),
        "total_valuations": db.query(func.count(PropertyValuation.id)).scalar(),
        "total_amenities": db.query(func.count(Amenity.id)).scalar(),
        "properties_by_country": by_country,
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
    """
    Provenance and completeness checks, run live against the data.

    This used to read data_quality_runs, a table that has never held a row, so
    it always reported "0 runs, 0 passed, 0 failed" — the shape of a health
    check with none of the substance. These checks instead ask the questions
    that actually matter for this database: is anything synthetic, is anything
    unpositioned, and does anything carry a price that is not a price.
    """
    from sqlalchemy import text

    def scalar(sql: str, **kw) -> int:
        return db.execute(text(sql), kw).scalar() or 0

    properties = scalar("SELECT count(*) FROM properties")
    valuations = scalar("SELECT count(*) FROM property_valuations")
    checks = [
        {
            "name": "No synthetic rows in training scope",
            "detail": "Every valuation must come from a published roll or Price Paid.",
            "failures": scalar(
                "SELECT count(*) FROM property_valuations "
                "WHERE source NOT LIKE 'valuation_roll_%' AND source NOT LIKE 'land_registry%'"
            ),
            "of": valuations,
        },
        {
            "name": "Every property is positioned",
            "detail": "A property without coordinates cannot receive a spatial feature.",
            "failures": scalar("SELECT count(*) FROM properties WHERE latitude IS NULL"),
            "of": properties,
        },
        {
            "name": "Every property has an H3 cell",
            "detail": "Amenity features are joined on h3_9; a null cell silently drops out.",
            "failures": scalar("SELECT count(*) FROM properties WHERE h3_9 IS NULL"),
            "of": properties,
        },
        {
            "name": "Every valuation carries a positive value",
            "detail": "A zero or negative price is not a market value.",
            "failures": scalar("SELECT count(*) FROM property_valuations WHERE market_value <= 0"),
            "of": valuations,
        },
        {
            "name": "Every valuation is dated",
            "detail": "The model uses sale year; an undated row cannot be placed in time.",
            "failures": scalar(
                "SELECT count(*) FROM property_valuations WHERE valuation_date IS NULL"
            ),
            "of": valuations,
        },
    ]
    for check in checks:
        check["passed"] = check["failures"] == 0
        check["failure_rate"] = round(check["failures"] / check["of"], 6) if check["of"] else 0.0

    return {
        "checks": checks,
        "passed": sum(1 for c in checks if c["passed"]),
        "failed": sum(1 for c in checks if not c["passed"]),
        "note": "Computed live at request time; there is no stored run history.",
    }


@router.get("/models")
async def list_registered_models(
    _: User = Depends(require_superuser),
):
    """
    The evaluation artifacts on disk, one per country.

    Previously this aggregated ml_predictions — a table with no rows — and
    listed *_metadata.json files written by the legacy PredictionService, which
    depends on a feature_store neither ingest populates and so can serve nothing.
    What is real is the evaluation report each country's harness writes, and the
    honest spatial-block score inside it.
    """
    import json
    from pathlib import Path

    reports = []
    for path in sorted(Path("data/models").glob("evaluation_report*.json")):
        try:
            report = json.loads(path.read_text())
        except Exception:
            continue
        cv = report.get("cross_validation", [])

        def score(model: str, strategy: str, rows=cv) -> float | None:
            for row in rows:
                if row.get("model") == model and row.get("strategy") == strategy:
                    return row.get("r2")
            return None

        reports.append(
            {
                "artifact": path.name,
                "country": report.get("country", "ZA"),
                "generated_at": report.get("generated_at"),
                "training_rows": (report.get("dataset") or {}).get("valuations"),
                "regions": len((report.get("dataset") or {}).get("municipalities") or []),
                # The honest number and the flattering one, side by side, because
                # showing only the first invites the reader to assume the second.
                "r2_spatial_block": score("lightgbm", "spatial_block"),
                "r2_random_kfold": score("lightgbm", "random_kfold"),
                "r2_cross_region": score("lightgbm", "cross_town"),
                "r2_baseline_spatial_block": score("baseline_cell_median", "spatial_block"),
                "median_pct_error": (report.get("residuals") or {}).get("overall_median_pct_error"),
            }
        )
    return {"models": reports}


@router.get("/data-sources")
async def list_data_sources(
    db: Session = Depends(get_db),
    _: User = Depends(require_superuser),
):
    """
    Live status of each ingested dataset: provider, record count, freshness.

    The list used to include Suburbs, Property Sales, Crime Records, Economic
    Indicators, Census 2022, Flood Zones and Fire Risk Zones. Every one of those
    tables holds zero rows — their pipelines were written but never run — and
    listing them made an empty database look like a populated one. What is left
    is what has actually been ingested.
    """
    from app.infrastructure.db.models.amenity import Amenity
    from app.infrastructure.db.models.property import Property, PropertyValuation
    from sqlalchemy import func, text

    def count(model) -> int:
        return db.query(func.count()).select_from(model).scalar() or 0

    # db.rollback() in both handlers, and None rather than 0 on failure.
    #
    # A failed statement aborts the surrounding transaction in Postgres, so
    # without the rollback the first missing table made every query after it
    # raise InFailedSqlTransaction — each one caught here and reported as zero.
    # One absent table silently zeroed the entire panel, which is
    # indistinguishable from an empty database and considerably less true.
    def latest(table: str) -> str | None:
        try:
            ts = db.execute(text(f"SELECT max(created_at) FROM {table}")).scalar()
            return ts.isoformat() if ts else None
        except SQLAlchemyError:
            logger.warning("data-sources: could not read max(created_at) from %s", table)
            db.rollback()
            return None

    def raw_count(table: str) -> int | None:
        try:
            return db.execute(text(f"SELECT count(*) FROM {table}")).scalar() or 0
        except SQLAlchemyError:
            logger.warning("data-sources: could not count %s", table)
            db.rollback()
            return None

    sources = [
        {
            "name": "Properties",
            "provider": "ZA valuation rolls · HM Land Registry",
            "table": "properties",
            "records": count(Property),
            "last_updated": latest("properties"),
        },
        {
            "name": "Valuations and sales",
            "provider": "ZA municipal rolls (ArcGIS) · Price Paid (OGL)",
            "table": "property_valuations",
            "records": count(PropertyValuation),
            "last_updated": latest("property_valuations"),
        },
        {
            "name": "Amenities",
            "provider": "OpenStreetMap (Geofabrik / Overpass, ODbL)",
            "table": "amenities",
            "records": count(Amenity),
            "last_updated": latest("amenities"),
        },
        {
            "name": "Postcode centroids",
            "provider": "ONS Postcode Directory (OGL)",
            "table": "postcode_lookup",
            "records": raw_count("postcode_lookup"),
            "last_updated": None,
        },
        {
            "name": "Amenity features (H3 cells)",
            "provider": "Derived",
            "table": "h3_amenity_features",
            "records": raw_count("h3_amenity_features"),
            "last_updated": None,
        },
    ]
    return {"sources": sources}


@router.get("/logs")
async def get_system_logs(
    limit: int = Query(40, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(require_superuser),
):
    """Recent application activity from the persistent system_logs table."""
    from app.infrastructure.db.models.system_log import SystemLog
    from sqlalchemy import desc

    rows = db.query(SystemLog).order_by(desc(SystemLog.created_at)).limit(limit).all()
    return {
        "events": [
            {
                "timestamp": r.created_at.isoformat(),
                "level": r.level,
                "category": r.category,
                "message": r.message,
            }
            for r in rows
        ]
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
