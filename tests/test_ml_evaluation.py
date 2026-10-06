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


@pytest.mark.integration
def test_the_published_score_still_matches_the_real_data():
    """
    The band the published numbers live in, checked against the real database.

    Kept separate from the guard above and marked `integration`, because this
    one genuinely needs data. Deselect with -m "not integration".
    """
    pytest.importorskip("lightgbm")
    from app.infrastructure.db.base import SessionLocal
    from app.infrastructure.ml.evaluation import run_evaluation
    from sqlalchemy.exc import SQLAlchemyError

    try:
        db = SessionLocal()
        report, _ = run_evaluation(db, n_splits=3)
    except SQLAlchemyError as exc:
        # Narrow: a missing database is an environment fact, but an assertion
        # failure below must never be swallowed the way it used to be.
        pytest.skip(f"database unavailable: {exc}")

    table = report.to_frame().set_index(["model", "strategy"])["r2"]
    spatial_r2 = table[("lightgbm", "spatial_block")]
    assert 0.2 < spatial_r2 < 0.9, f"honest R² drifted out of its expected band: {spatial_r2:.3f}"
