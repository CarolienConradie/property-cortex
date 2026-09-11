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

Every handler here is a plain `def`, and that is load-bearing. FastAPI runs an
`async def` handler on the event loop and a `def` handler in a threadpool. All
thirty-six used to be `async def`, none of them awaited anything, and all of
them call a synchronous SQLAlchemy session — so each database call blocked the
loop, and the server handled one request at a time whatever the worker count.
Against the full dataset this was not theoretical: one slow coverage query ran
for eight minutes, and for all eight `/recommender/preferences`, which touches no
database and returns a constant, timed out behind it. Do not make a handler
`async` unless it awaits real async I/O all the way down.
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
