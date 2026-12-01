"""
The public demo: what makes it read-only, and what it is allowed to claim.

The demo is a static bundle on Firebase Hosting. Its read-only guarantee is not
a permission check but the absence of a backend — and the absence of any way to
configure one, because the application addresses its API with a relative path
and ships no environment variable that names an origin. That is a property of
the source, so it is asserted against the source here. The behavioural half —
every mutating path attempted and refused — lives in
`frontend/src/demo/adapter.test.ts`, which runs under vitest.

The second half of this file is about honesty. The demo shows 24,180 sales
beside an evaluation computed over 2,000,006, in three districts the model
trained on, with three features substituted by training medians. Each of those
is a caveat a reviewer cannot discover for themselves, so the manifest has to
carry it and these tests keep it there.
"""

from __future__ import annotations

import gzip
import json
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
FRONTEND = REPO / "frontend/src"
BUNDLE = REPO / "frontend/public/demo"

# Firebase Hosting on the Spark plan, from firebase.google.com/pricing:
# 10 GB stored and 360 MB of data transfer PER DAY. The daily figure is the one
# that binds — the site stops serving for the rest of the day when it is hit —
# so the size of a cold visit decides how many people can look at this before
# it goes dark. No payment method is required, and that is the point of being
# on Spark rather than Blaze.
SPARK_DAILY_TRANSFER_BYTES = 360 * 1000 * 1000
# A cold visit that loads everything, including both Parquet files, must leave
# room for at least this many a day.
MIN_VISITS_PER_DAY = 100

# Committed, because they are small enough to read in a diff. These are
# asserted everywhere, CI included.
COMMITTED_FILES = [
    "evaluation.json",
    "coverage.json",
    # A separate file from coverage.json, and a separate endpoint: the district
    # shapes the evaluation page draws. Serving only the table left that page
    # captioned "0 districts" over an empty map.
    "map_coverage.json",
    "valuations.json",
    "manifest.json",
]
# Gitignored: 991 KB and 832 KB against pre-commit's 500 KB limit. Present only
# on a machine that has run the export, so anything needing them skips in CI.
GENERATED_FILES = ["sales.parquet", "amenities.parquet"]
REQUIRED_FILES = COMMITTED_FILES + GENERATED_FILES


# --------------------------------------------- the demo cannot reach a backend


def test_the_api_is_addressed_by_a_relative_path():
    """
    `apiUrl` must build a relative path and nothing else.

    This is the whole reason a static deployment is safe: there is no origin in
    the bundle, so there is no deployment setting that could point the demo at
    the real database. An absolute URL here would undo that quietly.
    """
    source = (FRONTEND / "lib/utils.ts").read_text()
    # Sliced to the `return`, not to the first `}`: the template literal
    # `/api/v1${path}` contains one, so cutting at it drops the thing under test.
    body = source[source.index("export function apiUrl") :]
    body = body[: body.index(";", body.index("return"))]
    assert "`/api/v1${path}`" in body
    assert "http" not in body


def test_no_frontend_environment_variable_names_a_backend():
    """
    The only VITE_ variable this build reads is the demo flag.

    A `VITE_API_URL` would be the single environment variable between a demo and
    real data that this demo is designed not to have.
    """
    referenced: set[str] = set()
    for path in FRONTEND.rglob("*.ts*"):
        for line in path.read_text().splitlines():
            if "import.meta.env." in line:
                for fragment in line.split("import.meta.env.")[1:]:
                    name = ""
                    for char in fragment:
                        if char.isalnum() or char == "_":
                            name += char
                        else:
                            break
                    if name:
                        referenced.add(name)
    # BASE_URL is Vite's own, and resolves within the deployment.
    assert referenced <= {"VITE_DEMO", "BASE_URL"}, (
        f"unexpected build-time variables in the frontend: {sorted(referenced)}"
    )


def demo_guarded_regions(source: str) -> list[str]:
    """
    Every `{!DEMO && ( ... )}` block in App.tsx, found by matching parentheses.

    Textual rather than a full parse, but it has to be balanced: the protected
    routes sit inside one guard together, so a test that demanded `!DEMO` on
    each line would be asserting a shape of the file rather than its meaning.
    """
    regions: list[str] = []
    marker = "{!DEMO && ("
    start = source.find(marker)
    while start != -1:
        depth = 0
        for index in range(start + len(marker) - 1, len(source)):
            if source[index] == "(":
                depth += 1
            elif source[index] == ")":
                depth -= 1
                if depth == 0:
                    regions.append(source[start : index + 1])
                    break
        start = source.find(marker, start + 1)
    return regions


@pytest.mark.parametrize(
    "route",
    ["/login", "/register", "/recommend", "/docs", "/ml", "/admin", "/api-keys"],
)
def test_the_demo_registers_no_route_for(route: str):
    """
    Authentication and operator pages are absent from the demo build, not hidden.

    Hiding a nav link leaves the route reachable by typing it. `/register` in
    particular posts to an endpoint that creates a real account, so the demo
    must have no page that can submit one.
    """
    source = (FRONTEND / "App.tsx").read_text()
    line = next(line for line in source.splitlines() if f'path="{route}"' in line)
    guarded = "!DEMO" in line or any(line in region for region in demo_guarded_regions(source))
    assert guarded, f"{route} is registered in the demo build: {line.strip()}"


def test_both_fetch_helpers_route_through_the_demo_adapter():
    """
    `lib/map.ts` reaches the network itself rather than through `apiFetch`.

    Intercepting only `apiFetch` would leave the map requesting
    /api/v1/map/properties from a host that has no such path.
    """
    for module in ("lib/utils.ts", "lib/map.ts"):
        source = (FRONTEND / module).read_text()
        assert "DEMO" in source and "demo/adapter" in source, f"{module} does not check DEMO"


def test_the_deployment_asks_not_to_be_indexed():
    """
    noindex is set in firebase.json, which is the only place that works.

    It used to live in `frontend/public/_headers`, which is Cloudflare's and
    Netlify's convention. Firebase Hosting ignores that file and would have
    published it as a static asset — a file stating headers that were not in
    force, which is worse than not having it.
    """
    config = json.loads((REPO / "firebase.json").read_text())
    (site,) = config["hosting"]
    assert site["public"] == "frontend/dist-demo"
    catch_all = next(h for h in site["headers"] if h["source"] == "**")
    robots = next(h for h in catch_all["headers"] if h["key"] == "X-Robots-Tag")
    assert "noindex" in robots["value"]
    assert not (REPO / "frontend/public/_headers").exists(), (
        "a _headers file here would be published by Firebase and obeyed by nobody"
    )


def test_the_entry_point_is_never_cached():
    """
    Both `/` and `/index.html`, because they are separate rules to Firebase.

    Only `/index.html` was listed, and the root answered with Firebase's
    default `max-age=3600`. Vite content-hashes the asset filenames, so a
    browser holding an hour-old index.html asks for asset bundles that the
    redeploy has already replaced — the demo would serve a stale page, or a
    broken one, for an hour after every data refresh.
    """
    config = json.loads((REPO / "firebase.json").read_text())
    (site,) = config["hosting"]
    for source in ("/", "/index.html"):
        rule = next(h for h in site["headers"] if h["source"] == source)
        cache = next(h for h in rule["headers"] if h["key"] == "Cache-Control")
        assert cache["value"] == "no-cache", source


def test_every_client_side_route_is_rewritten_to_the_app():
    """
    /map and /model-evaluation are client-side routes with no file behind them.
    Without a rewrite, Firebase answers its own 404 and every link into the
    demo except the root is broken.
    """
    config = json.loads((REPO / "firebase.json").read_text())
    (site,) = config["hosting"]
    rewritten = {r["source"] for r in site["rewrites"]}
    assert {"/", "/map", "/model-evaluation", "/properties"} <= rewritten
    assert all(r["destination"] == "/index.html" for r in site["rewrites"])


def test_the_host_does_not_rewrite_everything_to_the_app():
    """
    The rewrite is a list of routes, not `**`.

    With a catch-all, Firebase answered every path with index.html and a 200 —
    `POST /api/v1/auth/register` included. Nothing was created, because there
    is no backend behind it, but a registration endpoint answering 200 is
    indistinguishable from one that worked, and "refused" is the claim this
    demo makes. Anything not listed now matches nothing and gets a real 404.
    """
    config = json.loads((REPO / "firebase.json").read_text())
    (site,) = config["hosting"]
    sources = {r["source"] for r in site["rewrites"]}
    assert "**" not in sources
    for route in sources:
        assert not route.startswith("/api"), route
    # Routes the demo must not serve, catch-all or not.
    for hidden in ("/login", "/register", "/admin", "/api-keys", "/ml", "/docs", "/recommend"):
        assert hidden not in sources


def test_the_rewrites_cover_the_routes_the_demo_registers():
    """
    The two lists are maintained in different files and have to agree: a route
    added to App.tsx without a rewrite 404s on reload and on any direct link,
    which is exactly the kind of breakage nobody finds from the home page.
    """
    source = (FRONTEND / "App.tsx").read_text()
    guarded = demo_guarded_regions(source)
    registered = set()
    for line in source.splitlines():
        match = re.search(r'path="([^"]+)"', line)
        if not match or "!DEMO" in line:
            continue
        if any(line in region for region in guarded):
            continue
        registered.add(match.group(1))

    config = json.loads((REPO / "firebase.json").read_text())
    rewritten = {r["source"] for r in config["hosting"][0]["rewrites"]}
    for route in registered:
        # "/properties/:id" is served by the "/properties/**" glob.
        covered = route in rewritten or any(
            r.endswith("/**") and route.startswith(r[:-3]) for r in rewritten
        )
        assert covered, f"{route} is registered in the demo but has no Firebase rewrite"


# ------------------------------------------------------------ the bundle itself

requires_bundle = pytest.mark.skipif(
    not (BUNDLE / "manifest.json").exists(),
    reason=("demo bundle not built: PYTHONPATH=src/backend python scripts/build_demo_export.py"),
)

# Keyed on the Parquet rather than on the manifest, which is the distinction
# the first version of this file missed. The manifest IS committed, so a gate
# on it opens in CI and then demands two files that are deliberately absent —
# three tests failed on the first run of this branch for exactly that reason.
requires_parquet = pytest.mark.skipif(
    not (BUNDLE / "sales.parquet").exists(),
    reason=(
        "demo Parquet not built. It needs data/raw/osm/*.amenities.ndjson, "
        "which is 84 MB and not committed, so the data half of the bundle is "
        "built on a machine that has it rather than in CI: "
        "PYTHONPATH=src/backend python scripts/build_demo_export.py"
    ),
)


@requires_bundle
@pytest.mark.parametrize("name", COMMITTED_FILES)
def test_the_bundle_carries(name: str):
    assert (BUNDLE / name).exists(), f"{name} missing — rebuild the demo export"


@requires_parquet
@pytest.mark.parametrize("name", GENERATED_FILES)
def test_the_generated_half_of_the_bundle_is_present(name: str):
    assert (BUNDLE / name).exists(), f"{name} missing — rebuild the demo export"


@pytest.mark.parametrize("name", COMMITTED_FILES + GENERATED_FILES)
def test_each_bundle_file_is_committed_or_ignored_as_this_file_says(name: str):
    """
    The two lists above against what git actually tracks.

    This is the guard the first version of this file did not have. The split
    between committed JSON and ignored Parquet is a real decision — the JSON is
    small enough to read in a diff, the Parquet is not — but it was recorded
    only in a comment, so a test gated on the wrong half passed locally, where
    every file exists, and failed in CI, where half of them do not.
    """
    tracked = (
        subprocess.run(
            ["git", "ls-files", "--error-unmatch", f"frontend/public/demo/{name}"],
            capture_output=True,
            cwd=REPO,
        ).returncode
        == 0
    )
    assert tracked == (name in COMMITTED_FILES), (
        f"{name} is {'tracked' if tracked else 'not tracked'} by git, which "
        f"contradicts this file's lists — update one or the other"
    )


@requires_bundle
def test_a_cold_visit_leaves_room_for_a_days_worth_of_them():
    """
    The whole deployed bundle, as bytes over the wire, against Spark's daily
    transfer allowance.

    An upper bound on one visit: nobody loads every file (the Parquet pair is
    fetched only when the map or the search is opened). Text is counted
    gzipped, because Firebase serves it so; Parquet is counted raw, because it
    is already zstd-compressed and gzip buys nothing on it.

    This is the test that would have caught self-hosting DuckDB-WASM. Its
    33 MB would have put a single visit at a tenth of the daily allowance,
    which is why the engine is fetched from jsDelivr instead and why that is a
    size decision rather than a preference.
    """
    deployed = REPO / "frontend/dist-demo"
    if not deployed.exists():
        pytest.skip("demo bundle not built: cd frontend && npm run build:demo")

    total = 0
    for path in deployed.rglob("*"):
        if not path.is_file():
            continue
        raw = path.read_bytes()
        compressible = path.suffix in {".html", ".js", ".css", ".json", ".svg", ".geojson"}
        total += len(gzip.compress(raw, 6)) if compressible else len(raw)

    budget = SPARK_DAILY_TRANSFER_BYTES // MIN_VISITS_PER_DAY
    daily_mb = SPARK_DAILY_TRANSFER_BYTES / 1e6
    assert total <= budget, (
        f"a cold visit transfers {total / 1e6:.2f} MB; Spark's {daily_mb:.0f} MB/day "
        f"leaves {budget / 1e6:.2f} MB if {MIN_VISITS_PER_DAY} a day are to see it"
    )


@requires_bundle
def test_the_manifest_says_the_demo_districts_were_trained_on():
    """
    The single most misleading thing the demo could do is show a valuation on
    known ground without saying so. All three of the extract's districts are
    among the sixteen the model trained on, which makes every prediction here
    the spatial-block case (R^2 0.679) and never the cross-district one (0.175).
    """
    manifest = json.loads((BUNDLE / "manifest.json").read_text())
    caveats = " ".join(manifest["caveats"]).lower()
    assert "in-sample" in caveats or "trained" in caveats
    assert "cross-district" in caveats


@requires_bundle
def test_the_manifest_declares_the_substituted_features():
    manifest = json.loads((BUNDLE / "manifest.json").read_text())
    sources = manifest["model"]["feature_sources"]
    # Measured from real OpenStreetMap geography, through the project's own
    # per-H3-cell amenity view.
    assert sources["amenity_count_1km"] == "measured"
    assert sources["dist_education_m"] == "measured"
    # No DEM and no building footprints on this machine, so these are the
    # medians the model was fitted on, and must not be presented as measured.
    for feature in ("dist_coast_m", "elevation_m", "terrain_roughness_m"):
        assert sources[feature] == "training_median"
    for feature in ("building_count", "footprint_ratio"):
        assert sources[feature] == "absent"


@requires_bundle
def test_the_manifest_credits_the_licences_that_require_it():
    """Both Crown-copyright sources and OpenStreetMap require attribution."""
    manifest = json.loads((BUNDLE / "manifest.json").read_text())
    attributions = " ".join(s.get("attribution", "") for s in manifest["sources"])
    assert "HM Land Registry" in attributions
    assert "Open Government Licence" in attributions
    assert "OpenStreetMap" in attributions


# ------------------------------------------------- the worked valuations are real


@requires_bundle
def test_every_valuation_is_served_with_a_calibrated_interval():
    """
    A prediction without its interval invites the reader to trust a number whose
    median error is 26%. The serving model carries a conformal correction
    measured on held-out blocks; the demo must ship the corrected bounds.
    """
    payload = json.loads((BUNDLE / "valuations.json").read_text())
    assert payload["valuations"], "no valuations exported"
    assert not payload["failures"], payload["failures"]
    for valuation in payload["valuations"]:
        interval = valuation["interval"]
        assert interval["calibrated"] is True
        assert interval["method"] == "conformalised_quantile_regression"
        assert interval["lower"] < valuation["predicted_value"] < interval["upper"]
        # The uncorrected band is carried too, so the correction can be seen
        # rather than taken on trust — and the correction widens, so the raw
        # band sits inside the served one rather than beside it. Measured at
        # 64% coverage uncalibrated against a nominal 80%, which is why the
        # served interval is the wider one.
        assert interval["uncalibrated"]["lower"] >= interval["lower"]
        assert interval["uncalibrated"]["upper"] <= interval["upper"]
        assert interval["widened_by"] >= 1.0


@requires_bundle
def test_every_valuation_is_against_a_real_recorded_sale():
    """
    Each worked example states the price HM Land Registry actually recorded, so
    the model can be seen to be wrong where it is wrong.
    """
    payload = json.loads((BUNDLE / "valuations.json").read_text())
    for valuation in payload["valuations"]:
        demo = valuation["demo"]
        assert demo["recorded_price"] > 0
        assert demo["district"] in {"blackpool", "york", "cornwall"}
        assert demo["district_in_training_set"] is True
        assert valuation["roll_value"] == demo["recorded_price"]


@requires_bundle
def test_the_demo_does_not_claim_the_published_evaluation_as_its_own():
    """
    The evaluation shipped beside the map is the full published run, over
    2,000,006 sales in sixteen districts. The map holds 24,180 in three. The
    manifest has to keep the two apart, because on screen they sit together.
    """
    manifest = json.loads((BUNDLE / "manifest.json").read_text())
    evaluation = json.loads((BUNDLE / "evaluation.json").read_text())
    assert evaluation["dataset"]["valuations"] > 10 * manifest["counts"]["sales"]
    assert len(manifest["districts"]) == 3
    assert len(evaluation["dataset"]["regions_evaluated"]) == 16
    joined = " ".join(manifest["caveats"])
    assert f"{manifest['counts']['sales']:,}" in joined
    assert f"{evaluation['dataset']['valuations']:,}" in joined


@requires_parquet
def test_the_bundle_carries_no_personal_data():
    """
    The extract's columns are fixed and public. This asserts the exported sales
    table did not acquire anything else on the way through the database — a
    name, an owner, an email, a free-text address.
    """
    import duckdb

    columns = {
        row[0]
        for row in duckdb.connect()
        .execute(f"DESCRIBE SELECT * FROM read_parquet('{BUNDLE / 'sales.parquet'}')")
        .fetchall()
    }
    forbidden = {"name", "owner", "email", "phone", "street", "paon", "saon", "address"}
    leaked = columns & forbidden
    assert not leaked, f"unexpected columns in the demo export: {leaked}"


@requires_bundle
def test_the_evaluation_pages_coverage_map_has_a_shape_per_district():
    """
    Each district is drawn as the concave hull of the properties actually held,
    which is a footprint and not an administrative boundary. A feature without
    geometry renders as nothing, and the page would silently show fewer
    districts than it names.
    """
    collection = json.loads((BUNDLE / "map_coverage.json").read_text())
    assert collection["type"] == "FeatureCollection"
    assert len(collection["features"]) == 3
    for feature in collection["features"]:
        assert feature["geometry"] is not None, feature["properties"]["municipality"]
        assert feature["geometry"]["type"] in {"Polygon", "MultiPolygon"}
        assert feature["properties"]["properties_count"] > 0
        assert len(feature["properties"]["centre"]) == 2
