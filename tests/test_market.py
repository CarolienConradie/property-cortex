def test_market_overview_is_public(client):
    """Headline platform stats must render without authentication."""
    response = client.get("/api/v1/market/overview")
    assert response.status_code == 200

    data = response.json()
    assert "platform_stats" in data
    for key in (
        "total_properties",
        "total_suburbs",
        "total_sales",
        "total_predictions",
    ):
        assert key in data["platform_stats"]
        assert isinstance(data["platform_stats"][key], int)


def test_market_overview_does_not_leak_etl_status(client):
    """ETL/admin internals must stay on the guarded admin endpoint only."""
    data = client.get("/api/v1/market/overview").json()
    assert "etl_status" not in data
