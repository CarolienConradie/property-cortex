import os
from unittest.mock import patch

import pytest
from app.infrastructure.pipelines.epc import (
    LOCAL_AUTHORITIES,
    EPCCredentialsError,
    EPCPipeline,
)


@patch.dict(os.environ, {"EPC_EMAIL": "", "EPC_API_KEY": ""}, clear=False)
def test_refuses_to_run_without_credentials():
    """
    A silent half-load is the dangerous failure here: floor area would stay null
    and look like the data simply does not exist, which is the exact illusion
    this project exists to avoid. It must raise instead.
    """
    pipeline = EPCPipeline(db=None)
    with pytest.raises(EPCCredentialsError, match="EPC_EMAIL and EPC_API_KEY"):
        pipeline.extract()


@patch.dict(os.environ, {"EPC_EMAIL": "a@b.com", "EPC_API_KEY": "key"}, clear=False)
def test_builds_basic_auth_header():
    header = EPCPipeline(db=None)._auth_header()
    # "a@b.com:key" base64-encoded
    assert header["Authorization"] == "Basic YUBiLmNvbTprZXk="
    assert header["Accept"] == "text/csv"


def test_covers_every_price_paid_district():
    """
    Every district we hold sales for needs an EPC authority name, or that
    district silently gets no floor area at all.
    """
    from app.infrastructure.pipelines.epc import DISTRICT_TO_EPC_AUTHORITY
    from app.infrastructure.pipelines.land_registry import DISTRICTS

    for district in DISTRICTS:
        assert district in DISTRICT_TO_EPC_AUTHORITY, f"{district} has no EPC authority mapping"
    assert set(DISTRICT_TO_EPC_AUTHORITY.values()) == set(LOCAL_AUTHORITIES)


@patch.dict(os.environ, {"EPC_EMAIL": "a@b.com", "EPC_API_KEY": "key"}, clear=False)
def test_keeps_only_the_most_recent_certificate_per_address():
    """A property re-certified over the years must not appear twice."""
    pipeline = EPCPipeline(db=None)
    raw = [
        {
            "postcode": "BN1 1AA",
            "address1": "1 High Street",
            "total-floor-area": "70",
            "number-habitable-rooms": "3",
            "inspection-date": "2012-05-01",
        },
        {
            "postcode": "BN1 1AA",
            "address1": "1 High Street",
            "total-floor-area": "95",
            "number-habitable-rooms": "4",
            "inspection-date": "2023-09-14",
        },
    ]
    df = pipeline.transform(raw)
    assert df.height == 1
    assert df["floor_area_sq_m"][0] == 95.0
    assert df["habitable_rooms"][0] == 4


@patch.dict(os.environ, {"EPC_EMAIL": "a@b.com", "EPC_API_KEY": "key"}, clear=False)
def test_discards_zero_and_unparseable_measurements():
    pipeline = EPCPipeline(db=None)
    raw = [
        {
            "postcode": "BN1 1AB",
            "address1": "2 High Street",
            "total-floor-area": "0",
            "number-habitable-rooms": "NO DATA!",
            "inspection-date": "2020-01-01",
        }
    ]
    df = pipeline.transform(raw)
    assert df["floor_area_sq_m"][0] is None
    assert df["habitable_rooms"][0] is None
