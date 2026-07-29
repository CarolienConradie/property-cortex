from app.infrastructure.rag.assistant import _classify_query, _generate_summary


def test_classify_property_query():
    assert _classify_query("show me houses with 3 bedrooms") == "property"
    assert _classify_query("property market value") == "property"
    assert _classify_query("apartment in Cape Town") == "property"


def test_classify_suburb_query():
    assert _classify_query("what is the walk score for Claremont") == "suburb"
    assert _classify_query("crime rate in this neighbourhood") == "suburb"
    assert _classify_query("suburb population and income") == "suburb"


def test_classify_market_query():
    assert _classify_query("what is the current repo rate") == "market"
    assert _classify_query("inflation and CPI data") == "market"
    assert _classify_query("interest rate trends") == "market"


def test_classify_general_query():
    assert _classify_query("hello how are you") is None
    assert _classify_query("what can you do") is None


def test_generate_summary_no_results():
    summary = _generate_summary("test", [])
    assert "No relevant information" in summary


def test_generate_summary_with_suburb_results():
    results = [
        {
            "source_type": "suburb",
            "content": "Suburb: Claremont. Population: 25000",
            "metadata": {"name": "Claremont", "population": 25000},
        }
    ]
    summary = _generate_summary("tell me about Claremont suburb", results)
    assert "Claremont" in summary
    assert "25,000" in summary or "25000" in summary


def test_generate_summary_with_property_results():
    results = [
        {
            "source_type": "property",
            "content": "Property at SG code 12345. Type: house. 3 bedrooms.",
            "metadata": {},
        }
    ]
    summary = _generate_summary("find properties", results)
    assert "matching properties" in summary


def test_generate_summary_with_market_results():
    results = [
        {
            "source_type": "market",
            "content": "Repo rate: 8.25% as of 2026-01-15",
            "metadata": {},
        }
    ]
    summary = _generate_summary("what is the repo rate", results)
    assert "Market data" in summary


def test_generate_summary_fallback():
    results = [
        {
            "source_type": "amenity",
            "content": "School nearby",
            "metadata": {},
        }
    ]
    summary = _generate_summary("random query", results)
    assert "relevant results" in summary
