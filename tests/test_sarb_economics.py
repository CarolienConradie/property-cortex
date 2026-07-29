from app.infrastructure.pipelines.sarb_economics import SARB_INDICATORS, _parse_sarb_date


def test_sarb_indicators_defined():
    assert "repo_rate" in SARB_INDICATORS
    assert "prime_rate" in SARB_INDICATORS
    assert "cpi_headline" in SARB_INDICATORS
    assert "usd_zar" in SARB_INDICATORS
    assert "gdp_growth" in SARB_INDICATORS


def test_each_indicator_has_required_fields():
    for code, info in SARB_INDICATORS.items():
        assert "name" in info, f"{code} missing name"
        assert "bp_code" in info, f"{code} missing bp_code"
        assert "frequency" in info, f"{code} missing frequency"
        assert info["bp_code"].startswith("KBP"), f"{code} bp_code should start with KBP"


def test_all_bp_codes_unique():
    codes = [info["bp_code"] for info in SARB_INDICATORS.values()]
    assert len(codes) == len(set(codes))


def test_parse_sarb_date_iso():
    from datetime import date
    assert _parse_sarb_date("2025-01-15") == date(2025, 1, 15)
    assert _parse_sarb_date("2024-12-01") == date(2024, 12, 1)


def test_parse_sarb_date_slash():
    from datetime import date
    assert _parse_sarb_date("2025/01/15") == date(2025, 1, 15)
    assert _parse_sarb_date("2024/06/30") == date(2024, 6, 30)


def test_parse_sarb_date_monthly():
    from datetime import date
    assert _parse_sarb_date("2025-01") == date(2025, 1, 1)
    assert _parse_sarb_date("2024-12") == date(2024, 12, 1)


def test_parse_sarb_date_invalid():
    assert _parse_sarb_date("") is None
    assert _parse_sarb_date("invalid") is None
    assert _parse_sarb_date(None) is None


def test_sarb_indicators_all_frequencies_valid():
    valid = {"daily", "monthly", "quarterly"}
    for code, info in SARB_INDICATORS.items():
        assert info["frequency"] in valid, f"{code} has invalid frequency: {info['frequency']}"
