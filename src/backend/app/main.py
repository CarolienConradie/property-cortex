import logging
from contextlib import asynccontextmanager

import fastapi.encoders as encoders
import sentry_sdk
from app.api.v1 import router as api_v1_router
from app.core.config import settings
from app.infrastructure.analytics import analytics
from app.infrastructure.pipelines.analytics_refresh import AnalyticsRefreshPipeline
from app.infrastructure.pipelines.census2022 import Census2022Pipeline
from app.infrastructure.pipelines.clustering import NeighbourhoodClusteringPipeline
from app.infrastructure.pipelines.data_quality import DataQualityPipeline
from app.infrastructure.pipelines.features import FeatureEngineeringPipeline, SuburbFeaturePipeline
from app.infrastructure.pipelines.model_training import ModelTrainingPipeline
from app.infrastructure.pipelines.orchestrator import orchestrator
from app.infrastructure.pipelines.osm_import import OSMImportPipeline
from app.infrastructure.pipelines.private_property import PrivatePropertyPipeline
from app.infrastructure.pipelines.rag_indexing import RAGIndexingPipeline
from app.infrastructure.pipelines.rawson import RawsonPipeline
from app.infrastructure.pipelines.saps_crime import SAPSCrimePipeline
from app.infrastructure.pipelines.sarb_economics import SARBEconomicPipeline
from app.infrastructure.pipelines.valuation_roll import (
    HessequaValuationRollPipeline,
    MosselBayValuationRollPipeline,
    OudtshoornValuationRollPipeline,
    TheewaterskloofValuationRollPipeline,
)
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from geoalchemy2 import WKBElement
from geoalchemy2.shape import to_shape

_original_jsonable = encoders.jsonable_encoder


def _patched_jsonable_encoder(obj, *args, **kwargs):
    if isinstance(obj, WKBElement):
        return to_shape(obj).__geo_interface__
    return _original_jsonable(obj, *args, **kwargs)


encoders.jsonable_encoder = _patched_jsonable_encoder

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.sentry_dsn:
        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.environment.value,
        )
    orchestrator.register("feature_engineering", FeatureEngineeringPipeline)
    orchestrator.register("suburb_features", SuburbFeaturePipeline)
    orchestrator.register("model_training", ModelTrainingPipeline)
    orchestrator.register("census_2022", Census2022Pipeline)
    orchestrator.register("neighbourhood_clusters", NeighbourhoodClusteringPipeline)
    orchestrator.register("rag_indexing", RAGIndexingPipeline)
    orchestrator.register("analytics_refresh", AnalyticsRefreshPipeline)
    orchestrator.register("data_quality", DataQualityPipeline)
    orchestrator.register("osm_import", OSMImportPipeline)
    orchestrator.register("private_property", PrivatePropertyPipeline)
    orchestrator.register("rawson", RawsonPipeline)

    orchestrator.register("valuation_roll_oudtshoorn", OudtshoornValuationRollPipeline)
    orchestrator.register("valuation_roll_mosselbay", MosselBayValuationRollPipeline)
    orchestrator.register("valuation_roll_hessequa", HessequaValuationRollPipeline)
    orchestrator.register("valuation_roll_theewaterskloof", TheewaterskloofValuationRollPipeline)
    orchestrator.register("saps_crime", SAPSCrimePipeline)
    orchestrator.register("sarb_economics", SARBEconomicPipeline)
    _ = analytics.conn
    logger.info("DuckDB analytics engine initialized")

    from app.core.logging import install_db_log_handler

    install_db_log_handler()
    logger.info("Registered all pipelines with orchestrator")
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_v1_router, prefix="/api/v1")


@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}
