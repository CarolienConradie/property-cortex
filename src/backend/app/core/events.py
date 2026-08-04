"""Structured application-event logging into the ``system_logs`` table.

``log_event`` is deliberately best-effort: it never raises, so a logging failure
can never break the request or job that emitted it. Business code calls it for
notable events (ETL runs, predictions, validations); the WARNING+ logging
handler in :mod:`app.core.logging` calls it for errors and warnings.
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)

VALID_LEVELS = {"info", "success", "warning", "error"}


def log_event(
    level: str,
    category: str,
    message: str,
    context: dict | None = None,
) -> None:
    """Persist one activity-log row in its own short-lived session."""
    # Skip under pytest: log_event uses the app SessionLocal (not the isolated
    # test session), so writing here would pollute the dev database.
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return

    from app.infrastructure.db.base import SessionLocal
    from app.infrastructure.db.models.system_log import SystemLog

    session = SessionLocal()
    try:
        session.add(
            SystemLog(
                level=level if level in VALID_LEVELS else "info",
                category=(category or "app")[:80],
                message=message,
                context=context,
            )
        )
        session.commit()
    except Exception:  # noqa: BLE001 - logging must never break the caller
        session.rollback()
    finally:
        session.close()
