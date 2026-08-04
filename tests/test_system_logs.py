"""Tests for the Admin System Logs feed backed by the system_logs table."""

from app.core.auth import hash_password
from app.infrastructure.db.models.auth import User
from app.infrastructure.db.models.system_log import SystemLog


def _superuser_headers(client, db_session) -> dict[str, str]:
    db_session.add(
        User(
            email="logadmin@example.com",
            display_name="Log Admin",
            password_hash=hash_password("test1234"),
            is_superuser=True,
        )
    )
    db_session.commit()
    token = client.post(
        "/api/v1/auth/login",
        json={"email": "logadmin@example.com", "password": "test1234"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_logs_endpoint_returns_persisted_events(client, db_session):
    db_session.add(SystemLog(level="success", category="etl", message="Pipeline 'demo' completed"))
    db_session.commit()

    resp = client.get("/api/v1/admin/logs", headers=_superuser_headers(client, db_session))
    assert resp.status_code == 200

    events = resp.json()["events"]
    assert any(
        e["message"] == "Pipeline 'demo' completed" and e["level"] == "success" for e in events
    )


def test_logs_endpoint_requires_superuser(client):
    assert client.get("/api/v1/admin/logs").status_code in (401, 403)
