import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "load_parcel_geometries.py"


@pytest.fixture(scope="module")
def rings_to_geometry():
    spec = importlib.util.spec_from_file_location("load_parcel_geometries", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.rings_to_geometry


# ArcGIS winds exterior rings clockwise and holes counter-clockwise.
SQUARE_CW = [[0, 0], [0, 10], [10, 10], [10, 0], [0, 0]]
HOLE_CCW = [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]]
SECOND_CW = [[20, 0], [20, 5], [25, 5], [25, 0], [20, 0]]


def test_a_simple_parcel(rings_to_geometry):
    geom = rings_to_geometry([SQUARE_CW])
    assert geom.area == pytest.approx(100)


def test_a_hole_is_cut_out_not_added(rings_to_geometry):
    """A courtyard or an excised erf must reduce the parcel, not become a second one."""
    geom = rings_to_geometry([SQUARE_CW, HOLE_CCW])
    assert geom.area == pytest.approx(96)


def test_a_multi_part_parcel_keeps_every_part(rings_to_geometry):
    geom = rings_to_geometry([SQUARE_CW, SECOND_CW])
    assert geom.geom_type == "MultiPolygon"
    assert geom.area == pytest.approx(125)


def test_a_service_that_ignores_winding_still_yields_the_parcel(rings_to_geometry):
    """All rings counter-clockwise would otherwise be read as holes of nothing."""
    ccw_only = [list(reversed(SQUARE_CW))]
    assert rings_to_geometry(ccw_only).area == pytest.approx(100)


@pytest.mark.parametrize("rings", [None, [], [[[0, 0], [1, 1], [0, 0]]]])
def test_no_usable_ring_is_no_geometry(rings_to_geometry, rings):
    assert rings_to_geometry(rings) is None
