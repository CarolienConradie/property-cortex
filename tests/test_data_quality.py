"""Regression tests for the data-quality endpoints."""


def _auth_headers(client) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "dq@example.com",
            "display_name": "DQ User",
            "password": "securepassword123",
        },
    )
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_quality_summary_returns_200(client):
    """The summary aggregation must not 500 (regressed on a malformed cast)."""
    resp = client.get("/api/v1/data-quality/summary", headers=_auth_headers(client))
    assert resp.status_code == 200

    data = resp.json()
    for key in ("total_runs", "passed_runs", "failed_runs", "overall_success_rate"):
        assert key in data
    assert isinstance(data["suite_stats"], list)
    assert isinstance(data["recent_runs"], list)


def test_quality_summary_requires_auth(client):
    assert client.get("/api/v1/data-quality/summary").status_code == 401
