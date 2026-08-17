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

Reporting all three side by side is the point. The gap between the first and the
last is the size of the illusion.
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
}
