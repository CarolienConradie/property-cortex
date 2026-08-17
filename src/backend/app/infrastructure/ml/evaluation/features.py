"""
Neighbourhood price features that do not leak.

"What are properties around here worth?" is the strongest single predictor of a
property's value, and it is also the easiest feature to compute wrongly. Two
mistakes are routine:

1. Computing the neighbourhood average over the whole dataset before splitting.
   Every test row then contributes to a feature used to predict itself.
2. Including the subject property in its own neighbourhood average. In a thinly
   populated cell the property can dominate the mean, so the feature becomes a
   partial copy of the target.

`NeighbourhoodPriceEncoder` is a scikit-learn transformer, so it can only ever be
fitted on a training fold. Within that fold it uses leave-one-out means, so no
row contributes to its own feature. Cells unseen at fit time fall back through
progressively coarser geography rather than silently becoming null.
"""

import h3
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin

# Fallback ladder: an unseen cell borrows from its parent, then the town, then
# the global mean. Values are log-rand, so a plain mean is well behaved.
FALLBACK_RESOLUTIONS = (8, 7, 6)


class NeighbourhoodPriceEncoder(BaseEstimator, TransformerMixin):
    """
    Encodes local price level as the leave-one-out mean of log value in a cell.

    Parameters
    ----------
    cell_col:
        Column holding the finest H3 cell id.
    town_col:
        Column holding the municipality, used as the coarsest geographic fallback.
    min_samples:
        A cell needs at least this many training rows before its own mean is
        trusted; below that the parent cell's mean is used instead. Without this,
        a cell holding a single training row hands that row's value straight to
        its neighbour.
    """

    def __init__(
        self,
        cell_col: str = "h3_8",
        town_col: str = "municipality",
        min_samples: int = 5,
    ):
        self.cell_col = cell_col
        self.town_col = town_col
        self.min_samples = min_samples

    def fit(self, X: pd.DataFrame, y: np.ndarray):
        y = np.asarray(y, dtype=float)
        self.global_mean_ = float(y.mean())

        # Sums and counts per level, so leave-one-out is a subtraction at
        # transform time on the training fold.
        self.level_stats_ = {}
        for resolution in FALLBACK_RESOLUTIONS:
            keys = self._keys(X, resolution)
            frame = pd.DataFrame({"key": keys, "y": y})
            grouped = frame.groupby("key")["y"].agg(["sum", "count"])
            self.level_stats_[resolution] = grouped

        town = pd.DataFrame({"key": X[self.town_col].to_numpy(), "y": y})
        self.town_stats_ = town.groupby("key")["y"].agg(["sum", "count"])
        self.fitted_index_ = pd.Index(X.index)
        return self

    def _keys(self, X: pd.DataFrame, resolution: int) -> np.ndarray:
        cells = X[self.cell_col].to_numpy()
        if resolution == FALLBACK_RESOLUTIONS[0]:
            return cells
        return np.array([h3.cell_to_parent(c, resolution) for c in cells])

    def transform(self, X: pd.DataFrame, y: np.ndarray | None = None) -> pd.DataFrame:
        """
        Encode `X`. Pass `y` only when transforming the fold the encoder was
        fitted on, which activates leave-one-out; never pass it for a test fold.
        """
        n = len(X)
        out = np.full(n, np.nan)
        source = np.zeros(n, dtype=int)  # which level supplied each value
        y_arr = None if y is None else np.asarray(y, dtype=float)

        for resolution in FALLBACK_RESOLUTIONS:
            missing = np.isnan(out)
            if not missing.any():
                break
            keys = self._keys(X, resolution)
            stats = self.level_stats_[resolution]
            sums = stats["sum"].reindex(keys).to_numpy(dtype=float)
            counts = stats["count"].reindex(keys).to_numpy(dtype=float)

            if y_arr is not None:
                # Leave-one-out: remove this row's own contribution.
                sums = sums - y_arr
                counts = counts - 1.0

            usable = missing & (counts >= self.min_samples)
            out[usable] = sums[usable] / counts[usable]
            source[usable] = resolution

        missing = np.isnan(out)
        if missing.any():
            town_keys = X[self.town_col].to_numpy()
            sums = self.town_stats_["sum"].reindex(town_keys).to_numpy(dtype=float)
            counts = self.town_stats_["count"].reindex(town_keys).to_numpy(dtype=float)
            if y_arr is not None:
                sums = sums - y_arr
                counts = counts - 1.0
            usable = missing & (counts > 0)
            out[usable] = sums[usable] / counts[usable]
            source[usable] = 1

        out[np.isnan(out)] = self.global_mean_

        return pd.DataFrame(
            {"neighbourhood_log_value": out, "neighbourhood_level": source},
            index=X.index,
        )

    def get_feature_names_out(self, input_features=None):
        return np.array(["neighbourhood_log_value", "neighbourhood_level"])


def leaky_neighbourhood_feature(
    X: pd.DataFrame, y: np.ndarray, cell_col: str = "h3_8"
) -> pd.Series:
    """
    The wrong way, kept deliberately for the comparison in the writeup.

    Computes the cell mean over the entire dataset — train and test together —
    and includes each property in its own average. This is what "compute the
    features, then split" produces, and it is why the naive numbers look so good.
    """
    frame = pd.DataFrame({"cell": X[cell_col].to_numpy(), "y": np.asarray(y, dtype=float)})
    return frame.groupby("cell")["y"].transform("mean").set_axis(X.index)
