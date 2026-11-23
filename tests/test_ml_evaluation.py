import json
import os
from pathlib import Path

import h3
import numpy as np
import pandas as pd
import pytest
from app.infrastructure.ml.evaluation.features import (
    NeighbourhoodPriceEncoder,
    leaky_neighbourhood_feature,
)
from app.infrastructure.ml.evaluation.splits import (
    BLOCK_RESOLUTION,
    cross_town_splits,
    random_kfold,
    spatial_block_kfold,
    to_block,
)

# Two clusters far enough apart to land in different H3 blocks.
OUDTSHOORN = (-33.59, 22.20)
CALEDON = (-34.23, 19.43)


def make_frame(n_per_town=60, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for town, (lat0, lon0), level in (
        ("oudtshoorn", OUDTSHOORN, 12.5),
        ("theewaterskloof", CALEDON, 11.8),
    ):
        for i in range(n_per_town):
            lat = lat0 + rng.normal(0, 0.02)
            lon = lon0 + rng.normal(0, 0.02)
            rows.append(
                {
                    "municipality": town,
                    "latitude": lat,
                    "longitude": lon,
                    "h3_8": h3.latlng_to_cell(lat, lon, 8),
                    "log_value": level + rng.normal(0, 0.4),
                    "idx": f"{town}-{i}",
                }
            )
    return pd.DataFrame(rows).reset_index(drop=True)


# ------------------------------------------------------------------- splits


def test_spatial_blocks_never_span_train_and_test():
    """The whole point: a held-out neighbourhood must be absent from training."""
    df = make_frame()
    for train_idx, test_idx in spatial_block_kfold(df, n_splits=3):
        train_blocks = {to_block(c) for c in df.iloc[train_idx]["h3_8"]}
        test_blocks = {to_block(c) for c in df.iloc[test_idx]["h3_8"]}
        assert not (train_blocks & test_blocks)


def test_random_kfold_does_leak_blocks():
    """
    Documents the failure being measured: random splitting puts the same
    neighbourhood on both sides, which is why its scores are inflated.
    """
    df = make_frame()
    overlaps = []
    for train_idx, test_idx in random_kfold(df, n_splits=3):
        train_blocks = {to_block(c) for c in df.iloc[train_idx]["h3_8"]}
        test_blocks = {to_block(c) for c in df.iloc[test_idx]["h3_8"]}
        overlaps.append(len(train_blocks & test_blocks))
    assert all(o > 0 for o in overlaps)


def test_cross_town_holds_out_a_whole_municipality():
    df = make_frame()
    seen = []
    for train_idx, test_idx in cross_town_splits(df):
        train_towns = set(df.iloc[train_idx]["municipality"])
        test_towns = set(df.iloc[test_idx]["municipality"])
        assert not (train_towns & test_towns)
        assert len(test_towns) == 1
        seen.append(test_towns.pop())
    assert sorted(seen) == ["oudtshoorn", "theewaterskloof"]


def test_cross_town_requires_two_towns():
    df = make_frame().query("municipality == 'oudtshoorn'")
    with pytest.raises(ValueError, match="2\\+ municipalities"):
        list(cross_town_splits(df))


def test_spatial_block_rejects_too_few_blocks():
    df = make_frame(n_per_town=3)
    with pytest.raises(ValueError, match="spatial blocks"):
        list(spatial_block_kfold(df, n_splits=50))


def test_block_resolution_is_coarser_than_the_feature_cell():
    """
    Blocking at the feature resolution would ring a held-out cell with training
    cells and hand the signal straight back.
    """
    assert BLOCK_RESOLUTION < 8
    cell = h3.latlng_to_cell(*OUDTSHOORN, 8)
    assert h3.get_resolution(to_block(cell)) == BLOCK_RESOLUTION


def test_spatial_holdout_keeps_blocks_whole():
    """The replacement for train_test_split used by the ensemble trainer."""
    from app.infrastructure.ml.evaluation.splits import spatial_holdout

    df = make_frame()
    train_idx, test_idx = spatial_holdout(df["h3_8"], test_size=0.3)

    assert len(train_idx) and len(test_idx)
    assert len(train_idx) + len(test_idx) == len(df)
    assert not set(train_idx) & set(test_idx)

    train_blocks = {to_block(c) for c in df.iloc[train_idx]["h3_8"]}
    test_blocks = {to_block(c) for c in df.iloc[test_idx]["h3_8"]}
    assert not (train_blocks & test_blocks)


def test_spatial_holdout_is_deterministic():
    df = make_frame()
    first = spatial_holdout_indices(df)
    second = spatial_holdout_indices(df)
    assert np.array_equal(first[0], second[0])
    assert np.array_equal(first[1], second[1])


def spatial_holdout_indices(df):
    from app.infrastructure.ml.evaluation.splits import spatial_holdout

    return spatial_holdout(df["h3_8"], test_size=0.2)


def test_spatial_holdout_needs_more_than_one_block():
    from app.infrastructure.ml.evaluation.splits import spatial_holdout

    cell = h3.latlng_to_cell(*OUDTSHOORN, 8)
    with pytest.raises(ValueError, match="2\\+ spatial blocks"):
        spatial_holdout(pd.Series([cell] * 10))


# ------------------------------------------------------------------ encoder


def test_encoder_output_is_independent_of_test_targets():
    """
    The decisive test. Transform the same test rows twice, with the test targets
    altered in between. A leaking encoder would produce different features.
    """
    df = make_frame()
    train, test = df.iloc[:80], df.iloc[80:].copy()
    encoder = NeighbourhoodPriceEncoder(min_samples=2).fit(train, train["log_value"].to_numpy())

    first = encoder.transform(test)
    test["log_value"] = test["log_value"] + 100.0
    second = encoder.transform(test)

    pd.testing.assert_frame_equal(first, second)


def test_encoder_excludes_the_row_from_its_own_mean():
    """Leave-one-out: a property must not contribute to its own neighbourhood."""
    lat, lon = OUDTSHOORN
    cell = h3.latlng_to_cell(lat, lon, 8)
    train = pd.DataFrame(
        {
            "h3_8": [cell] * 4,
            "municipality": ["oudtshoorn"] * 4,
        }
    )
    y = np.array([10.0, 10.0, 10.0, 100.0])
    encoder = NeighbourhoodPriceEncoder(min_samples=2).fit(train, y)
    out = encoder.transform(train, y)["neighbourhood_log_value"].to_numpy()

    # The outlier's own feature is the mean of the other three, and the ordinary
    # rows see the outlier — neither sees itself.
    assert out[3] == pytest.approx(10.0)
    assert out[0] == pytest.approx((10.0 + 10.0 + 100.0) / 3)


def test_encoder_falls_back_for_unseen_cells():
    """An unseen cell borrows from coarser geography rather than becoming null."""
    df = make_frame()
    train = df[df["municipality"] == "oudtshoorn"]
    unseen = df[df["municipality"] == "theewaterskloof"]
    encoder = NeighbourhoodPriceEncoder(min_samples=2).fit(train, train["log_value"].to_numpy())

    out = encoder.transform(unseen)
    assert out["neighbourhood_log_value"].notna().all()
    assert np.isfinite(out["neighbourhood_log_value"]).all()


def test_encoder_respects_min_samples():
    """A cell with too few training rows must not hand over a single row's value."""
    lat, lon = OUDTSHOORN
    lonely = h3.latlng_to_cell(lat, lon, 8)
    crowded = h3.latlng_to_cell(lat + 0.5, lon + 0.5, 8)
    train = pd.DataFrame(
        {
            "h3_8": [lonely] + [crowded] * 8,
            "municipality": ["oudtshoorn"] * 9,
        }
    )
    y = np.array([99.0] + [10.0] * 8)
    encoder = NeighbourhoodPriceEncoder(min_samples=5).fit(train, y)

    probe = pd.DataFrame({"h3_8": [lonely], "municipality": ["oudtshoorn"]})
    value = encoder.transform(probe)["neighbourhood_log_value"].iloc[0]
    assert value != pytest.approx(99.0)


def test_leaky_feature_does_depend_on_test_targets():
    """The deliberate counter-example used in the writeup."""
    df = make_frame()
    y = df["log_value"].to_numpy()
    first = leaky_neighbourhood_feature(df, y)
    second = leaky_neighbourhood_feature(df, y + 5.0)
    assert not np.allclose(first.to_numpy(), second.to_numpy())


# ------------------------------------------------------- end-to-end regression


def leaky_frame(n_cells=40, per_cell=25, seed=0):
    """
    A frame whose price level is set per H3 cell, which is what makes spatial
    leakage measurable.

    Each cell gets its own level drawn independently, so knowing a cell's other
    properties tells you a great deal about this one, and knowing every *other*
    cell tells you almost nothing. A random split puts neighbours on both sides
    and scores well; holding out whole blocks does not. That gap is the thing
    the guard below protects, and it does not need a database to exist.
    """
    rng = np.random.default_rng(seed)
    rows = []
    for town, (lat0, lon0) in (("oudtshoorn", OUDTSHOORN), ("theewaterskloof", CALEDON)):
        for cell_index in range(n_cells):
            # Spread cells far enough apart to land in distinct blocks.
            lat = lat0 + (cell_index % 8) * 0.05 + rng.normal(0, 0.002)
            lon = lon0 + (cell_index // 8) * 0.05 + rng.normal(0, 0.002)
            cell_level = rng.normal(12.0, 0.9)
            for _ in range(per_cell):
                plat = lat + rng.normal(0, 0.004)
                plon = lon + rng.normal(0, 0.004)
                erf = float(rng.lognormal(6.2, 0.4))
                log_value = cell_level + 0.25 * (np.log(erf) - 6.2) + rng.normal(0, 0.12)
                rows.append(
                    {
                        "property_id": f"{town}-{len(rows)}",
                        "municipality": town,
                        "property_type": "house",
                        "category": "RESIDENTIAL",
                        "latitude": plat,
                        "longitude": plon,
                        "h3_8": h3.latlng_to_cell(plat, plon, 8),
                        "erf_size_sq_m": erf,
                        "market_value": float(np.exp(log_value)),
                        "valuation_date": pd.Timestamp("2024-01-01"),
                        "country_code": "GB",
                        # Price Paid's own description of the sale. Part of the
                        # UK design matrix, so the fixture carries them too.
                        "build_form": rng.choice(["detached", "semi_detached", "terraced"]),
                        "tenure": rng.choice(["freehold", "leasehold"]),
                        "new_build": bool(rng.random() < 0.1),
                    }
                )
    from app.infrastructure.ml.evaluation.harness import (
        prepare_model_columns,
        prepare_target_and_categories,
    )

    return prepare_model_columns(prepare_target_and_categories(pd.DataFrame(rows)))


def test_honest_score_is_materially_below_the_naive_score():
    """
    Regression guard for the project's headline claim: if a refactor lets
    spatial leakage back in, the spatial-block score climbs towards the
    random-split one.

    This used to open a real database connection, and CI never sets
    DATABASE_URL — only TEST_DATABASE_URL — so the connection failed, a bare
    `except Exception` turned that into a skip, and the run stayed green:

        tests/test_ml_evaluation.py::test_honest_score_is_materially_below_the
        _naive_score SKIPPED [46%]
        ======== 262 passed, 1 skipped in 19.40s ========

    The one test protecting the headline number had never run in CI. It runs on
    a synthetic frame now, so it runs everywhere and asserts the relationship
    rather than the specific figures, which belong to the data and move with it.
    """
    pytest.importorskip("lightgbm")
    from app.infrastructure.ml.evaluation import run_evaluation

    report, _ = run_evaluation(db=None, n_splits=3, df=leaky_frame())

    table = report.to_frame().set_index(["model", "strategy"])["r2"]
    random_r2 = table[("lightgbm", "random_kfold")]
    spatial_r2 = table[("lightgbm", "spatial_block")]

    assert random_r2 > 0.75, (
        f"random k-fold should look impressive on cell-level price structure; "
        f"got {random_r2:.3f}, so the fixture no longer reproduces the illusion"
    )
    assert spatial_r2 < random_r2 - 0.2, (
        f"spatial-block R² ({spatial_r2:.3f}) is suspiciously close to random "
        f"k-fold ({random_r2:.3f}) — leakage has probably returned"
    )


# ------------------------------------------------- the real-data guard's band

REPORT_GB = Path(__file__).resolve().parent.parent / "data/models/evaluation_report_GB.json"


def _published(strategy: str, model: str = "lightgbm") -> float:
    rows = json.loads(REPORT_GB.read_text())["cross_validation"]
    return next(r["r2"] for r in rows if r["model"] == model and r["strategy"] == strategy)


PUBLISHED_SPATIAL = _published("spatial_block")
PUBLISHED_RANDOM = _published("random_kfold")

# On unchanged data a re-run reproduces the published figure almost exactly: the
# sample is drawn by md5(id || seed) and LightGBM is seeded. The tolerance is for
# data that has genuinely changed since the report was written — a little over
# two of its fold-to-fold standard deviations (0.034).
HONEST_R2_TOLERANCE = 0.08
# How far below the random-split score the honest one must stay. The synthetic
# guard above asks for 0.2, on a frame built to exaggerate the gap; on the real
# data the gap is 0.157, so 0.1 leaves room for noise and none for leakage.
MIN_GAP_TO_RANDOM_SPLIT = 0.1


def honest_score_problems(
    spatial_r2: float, published_spatial: float, published_random: float
) -> list[str]:
    """What is wrong with a fresh spatial-block score, or nothing."""
    problems = []
    if abs(spatial_r2 - published_spatial) > HONEST_R2_TOLERANCE:
        problems.append(
            f"spatial-block R² {spatial_r2:.3f} is more than {HONEST_R2_TOLERANCE} from the "
            f"published {published_spatial:.3f}: regenerate the evaluation report, and the "
            "README and model card tables with it"
        )
    if spatial_r2 > published_random - MIN_GAP_TO_RANDOM_SPLIT:
        problems.append(
            f"spatial-block R² {spatial_r2:.3f} is within {MIN_GAP_TO_RANDOM_SPLIT} of the "
            f"random-split {published_random:.3f}: leakage has probably returned"
        )
    return problems


def test_the_real_data_guard_rejects_the_random_split_score():
    """
    The README says this guard "fails if spatial-block R² drifts back towards the
    random-split score". Its band was 0.2 < R² < 0.9, and the random-split score
    is 0.836 — inside it. Leakage could have returned in full and the guard would
    have passed.
    """
    assert honest_score_problems(PUBLISHED_RANDOM, PUBLISHED_SPATIAL, PUBLISHED_RANDOM)


def test_the_real_data_guard_rejects_drift_part_way_towards_it():
    assert honest_score_problems(0.77, PUBLISHED_SPATIAL, PUBLISHED_RANDOM)


def test_the_real_data_guard_rejects_a_collapse():
    """A broken feature pipeline shows up as a fall, which the band also has to catch."""
    assert honest_score_problems(0.45, PUBLISHED_SPATIAL, PUBLISHED_RANDOM)


def test_the_real_data_guard_accepts_the_published_score():
    assert honest_score_problems(PUBLISHED_SPATIAL, PUBLISHED_SPATIAL, PUBLISHED_RANDOM) == []


REAL_DB_FLAG = "PROPERTY_CORTEX_REAL_DB"


@pytest.mark.integration
def test_the_published_score_still_matches_the_real_data():
    """
    Re-run the published spatial-block evaluation on the real data, and compare.

    Opt in with PROPERTY_CORTEX_REAL_DB=1. It reads DATABASE_URL — the development
    database, 29.6m sales — and fits five models on two million rows, so it must
    never run by accident. It used to: whenever DATABASE_URL happened to connect
    it ran (for over 25 minutes locally, against the dev database), and whenever
    it did not, a caught SQLAlchemyError became a skip — which was every CI run:

        tests/test_ml_evaluation.py::test_the_published_score_... SKIPPED [48%]

    It also scored all 467 districts at three folds, where the published figure is
    sixteen districts at five, so it never compared like with like. The districts
    and the fold count now come from the report it is checking.
    """
    if os.environ.get(REAL_DB_FLAG) != "1":
        pytest.skip(
            f"opt-in: set {REAL_DB_FLAG}=1 to re-run the published spatial-block "
            "evaluation against DATABASE_URL"
        )
    pytest.importorskip("lightgbm")
    from app.infrastructure.db.base import SessionLocal
    from app.infrastructure.ml.evaluation import load_evaluation_frame, out_of_fold_predictions
    from sklearn.metrics import r2_score

    report = json.loads(REPORT_GB.read_text())
    regions = report["dataset"]["regions_evaluated"]
    folds = next(
        r["folds"]
        for r in report["cross_validation"]
        if r["model"] == "lightgbm" and r["strategy"] == "spatial_block"
    )

    # No try/except: once opted in, an unreachable database is a failure.
    with SessionLocal() as db:
        df = load_evaluation_frame(db, country="GB", regions=regions)

    predicted = out_of_fold_predictions(df, n_splits=folds).to_numpy()
    actual = df["log_value"].to_numpy()
    # The report averages per-fold R², so this does too.
    spatial_r2 = float(
        np.mean(
            [
                r2_score(actual[test], predicted[test])
                for _, test in spatial_block_kfold(df, n_splits=folds)
            ]
        )
    )
    print(f"spatial-block R² on the real data: {spatial_r2:.4f} (published {PUBLISHED_SPATIAL})")

    problems = honest_score_problems(spatial_r2, PUBLISHED_SPATIAL, PUBLISHED_RANDOM)
    assert not problems, "; ".join(problems)
