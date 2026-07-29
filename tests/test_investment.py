def test_investment_calculator(client):
    response = client.get(
        "/api/v1/investment/calculator"
        "?purchase_price=2000000"
        "&monthly_rent=15000"
        "&annual_appreciation=0.06"
        "&holding_period_years=5"
        "&deposit_percentage=0.10"
        "&interest_rate=0.115"
        "&bond_term_years=20"
    )
    assert response.status_code == 200
    data = response.json()
    assert "monthly" in data
    assert "returns" in data
    assert data["returns"]["roi_percentage"] is not None


def test_suburb_search(client):
    response = client.get("/api/v1/suburbs/search?q=claremont")
    assert response.status_code == 200
    data = response.json()
    assert "results" in data
