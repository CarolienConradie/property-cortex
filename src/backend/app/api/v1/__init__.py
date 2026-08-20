"""
The v1 API surface.

Deliberately small. Seven routers were removed once the data behind them was
audited: `for-sale-listings`, `suburbs`, `market`, `weather`, `analytics`,
`investment` and `data-quality` all queried tables holding zero rows, and none
of them was called by the frontend. `/market/overview` was the clearest case —
it returned one real number beside three zeros formatted to look like
statistics.

The same argument that removed five pages from the app applies to an API: an
endpoint that looks like a feature but returns an empty list is worse than an
endpoint that does not exist, because a reader has to run it to find out.
"""

from app.api.v1 import (
    admin,
    assistant,
    map,
    ml,
    properties,
    recommender,
)
from app.api.v1.auth.router import router as auth_router
from fastapi import APIRouter

router = APIRouter()

router.include_router(auth_router)
router.include_router(properties.router, prefix="/properties", tags=["Properties"])
router.include_router(map.router, prefix="/map", tags=["Map"])
router.include_router(ml.router, prefix="/ml", tags=["Machine Learning"])
router.include_router(recommender.router, prefix="/recommender", tags=["Recommender"])
router.include_router(admin.router, prefix="/admin", tags=["Admin"])
router.include_router(assistant.router, prefix="/assistant", tags=["AI Assistant"])
