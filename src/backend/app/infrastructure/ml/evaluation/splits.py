"""
Cross-validation strategies for spatially clustered property data.

Property values are strongly autocorrelated in space: two erven on the same
street are near-duplicates of each other. Random k-fold puts one in the training
set and its neighbour in the test set, so the model is scored on rows it has
effectively already seen. The result is an optimistic number that says nothing
about how the model behaves in a neighbourhood it was not trained on.

Each strategy here holds out a progressively harder unit:

    random          rows            — the naive, leaking baseline
    spatial_block   H3 cells        — whole neighbourhoods withheld
    cross_town      municipalities  — a town the model has never seen
    temporal        years           — a period that had not happened yet

Reporting all four side by side is the point. The gap between the first and the
rest is the size of the illusion.

The first three hold out space. `temporal` holds out time, which is a different
question and the one the application is actually asked: a buyer wants today's
price, and today is always after the last row the model was fitted on. It was
added last and is the least flattering of the four.
"""

from collections.abc import Iterator

import h3
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold, KFold

Split = tuple[np.ndarray, np.ndarray]

# Spatial blocks are coarser than the H3 level used for features. Blocking at the
# same resolution as the neighbourhood aggregate would leave a held-out cell
# surrounded by training cells, which leaks most of the signal straight back in.
BLOCK_RESOLUTION = 6


def to_block(cell: str, resolution: int = BLOCK_RESOLUTION) -> str:
    """Coarsen an H3 cell to the resolution used for spatial blocking."""
    return h3.cell_to_parent(cell, resolution)


def random_kfold(df: pd.DataFrame, n_splits: int = 5, seed: int = 42) -> Iterator[Split]:
    """
    Shuffled k-fold — included precisely because it is wrong for this data.

    Keep it in the report as the number a careless analysis would publish.
    """
    yield from KFold(n_splits=n_splits, shuffle=True, random_state=seed).split(df)


def spatial_block_kfold(
    df: pd.DataFrame,
    n_splits: int = 5,
    resolution: int = BLOCK_RESOLUTION,
    cell_col: str = "h3_8",
) -> Iterator[Split]:
    """
    Hold out whole H3 blocks, so every test row sits in a neighbourhood absent
    from training. This is the honest estimate of performance on new areas.
    """
    blocks = df[cell_col].map(lambda c: to_block(c, resolution))
    n_blocks = blocks.nunique()
    if n_blocks < n_splits:
        raise ValueError(
            f"Only {n_blocks} spatial blocks at resolution {resolution}; "
            f"need at least {n_splits}. Use a finer resolution."
        )
    yield from GroupKFold(n_splits=n_splits).split(df, groups=blocks)


class NotEnoughPeriodsError(ValueError):
    """Raised when the data cannot support the number of temporal folds asked for."""


# A year holding less than this share of a normal year's sales is treated as
# still filling up. Price Paid registers a sale weeks to months after it
# completes, so the latest year is always short and the one before it can be.
PARTIAL_YEAR_SHARE = 0.6


def last_complete_year(
    df: pd.DataFrame, year_col: str = "sale_year", min_share: float = PARTIAL_YEAR_SHARE
) -> int | None:
    """
    The most recent year that looks finished, judged from the data itself.

    Read from row counts rather than from today's date, because the thing that
    makes a year incomplete here is the registration lag, not the calendar: a
    file published in October carries almost none of September's sales and a
    thin August. Walking back from the newest year while each holds less than
    `min_share` of the median of the five years before it finds the last year
    worth scoring a fold on.

    Hardcoding a cutoff year would have been shorter and would be wrong by next
    quarter.
    """
    counts = df[year_col].dropna().value_counts().sort_index()
    if counts.empty:
        return None

    years = list(counts.index)
    for position in range(len(years) - 1, -1, -1):
        earlier = counts.iloc[max(0, position - 5) : position]
        if earlier.empty:
            break
        if counts.iloc[position] >= min_share * float(earlier.median()):
            return int(years[position])
    return int(years[0])


def temporal_splits(
    df: pd.DataFrame,
    year_col: str = "sale_year",
    n_splits: int = 5,
    last_test_year: int | None = None,
) -> Iterator[Split]:
    """
    Rolling origin: train on every sale before a year, test on that year.

    The only split here that holds out *time*, and the one that matches how the
    model is actually used — a buyer asks about today, and today is always after
    the last row the model was fitted on. Spatial blocking answers "an unseen
    neighbourhood, same period"; this answers "the same neighbourhoods, a period
    that had not happened yet".

    The window expands rather than slides: each fold keeps all the history it
    has, which is what a deployment would do. Folds are the most recent
    `n_splits` years, so the figure describes the recent market rather than an
    average over thirty years of very different ones.

    `last_test_year` holds back the final year. The current year is always
    partial — Price Paid registers a sale weeks to months after it completes —
    so scoring a fold on it would measure the reporting lag as much as the
    model.

    Note what this does to `sale_year`, which is a model feature: a tree cannot
    split past the largest value it was trained on, so every test year lands in
    the leaf for the last year of training. That is not a flaw in the split. It
    is the split revealing a property of the model that the other three cannot.
    """
    years = np.sort(df[year_col].dropna().unique())
    if last_test_year is not None:
        years = years[years <= last_test_year]

    # Every test year needs at least one earlier year to train on, so n_splits
    # test years need n_splits + 1 years present.
    if len(years) < n_splits + 1:
        raise NotEnoughPeriodsError(
            f"{n_splits} temporal folds need {n_splits + 1} distinct years of data "
            f"(one to train the first fold on); found {len(years)}"
            + (f" at or before {last_test_year}" if last_test_year is not None else "")
        )

    index = np.arange(len(df))
    values = df[year_col].to_numpy()
    for test_year in years[-n_splits:]:
        train = values < test_year
        test = values == test_year
        yield index[train], index[test]


def cross_town_splits(df: pd.DataFrame, town_col: str = "municipality") -> Iterator[Split]:
    """
    Leave-one-municipality-out: train on one town, predict another entirely.

    The hardest test available here, and the one that matters for a model meant
    to generalise beyond the towns whose rolls happen to be published.
    """
    towns = df[town_col].unique()
    if len(towns) < 2:
        raise ValueError(f"Cross-town evaluation needs 2+ municipalities, found {len(towns)}")
    index = np.arange(len(df))
    for town in sorted(towns):
        held_out = (df[town_col] == town).to_numpy()
        yield index[~held_out], index[held_out]


def spatial_holdout(
    cells: pd.Series,
    test_size: float = 0.2,
    resolution: int = BLOCK_RESOLUTION,
    seed: int = 42,
) -> Split:
    """
    A single train/test holdout that splits on whole spatial blocks.

    The drop-in replacement for `train_test_split` on geographic data: blocks are
    assigned entirely to one side, so no test row has a neighbour in training.
    Because blocks vary in size the realised test fraction is approximate.
    """
    blocks = cells.map(lambda c: to_block(c, resolution)).to_numpy()
    unique = np.unique(blocks)
    if len(unique) < 2:
        raise ValueError(f"Need 2+ spatial blocks at resolution {resolution}, found {len(unique)}")

    rng = np.random.default_rng(seed)
    shuffled = rng.permutation(unique)

    # Take whole blocks until the target test fraction is reached, always
    # leaving at least one block on each side.
    counts = pd.Series(blocks).value_counts()
    target = len(blocks) * test_size
    held_out: list[str] = []
    running = 0
    for block in shuffled[:-1]:
        if running >= target:
            break
        held_out.append(block)
        running += int(counts[block])

    mask = np.isin(blocks, held_out)
    index = np.arange(len(blocks))
    return index[~mask], index[mask]


STRATEGIES = {
    "random_kfold": random_kfold,
    "spatial_block": spatial_block_kfold,
    "cross_town": cross_town_splits,
    "temporal": temporal_splits,
}
