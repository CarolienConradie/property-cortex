# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %% [markdown]
# # 3 — Where the model fails
#
# Notebook 02 established that the honest score is R² ≈ 0.45. This one asks the more
# useful question: **which properties does it get wrong, and in which direction?**
#
# Every prediction here is out-of-fold under spatial blocking — each row is predicted by
# a model that never saw its neighbourhood.

# %%
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from app.infrastructure.db.base import SessionLocal
from app.infrastructure.ml.evaluation import load_evaluation_frame, out_of_fold_predictions

warnings.filterwarnings("ignore")
pd.set_option("display.width", 200)

db = SessionLocal()
df = load_evaluation_frame(db)
df["pred_log"] = out_of_fold_predictions(df, n_splits=5)
df["residual"] = df["pred_log"] - df["log_value"]
df["abs_pct_error"] = np.abs(np.expm1(df["residual"]))

print(f"median absolute percentage error: {df['abs_pct_error'].median():.1%}")

# %% [markdown]
# **A median error of 71% is poor.** Stating that plainly is the point of this notebook.
# The model is not fit for valuing an individual property; at best it indicates the
# broad level of a neighbourhood. The sections below explain where the error concentrates.

# %% [markdown]
# ## Failure mode 1: regression to the mean
#
# The single largest pattern. `residual` is in log space, so positive means the model
# over-predicts.

# %%
df["value_decile"] = pd.qcut(df["market_value"], 10, labels=False, duplicates="drop")
by_decile = df.groupby("value_decile").agg(
    n=("market_value", "size"),
    lowest=("market_value", "min"),
    highest=("market_value", "max"),
    median_pct_error=("abs_pct_error", "median"),
    median_residual=("residual", "median"),
)
by_decile.round(3)

# %%
fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
axes[0].bar(by_decile.index, by_decile["median_residual"], color="#2c3e50")
axes[0].axhline(0, color="#c0392b", lw=1)
axes[0].set_xlabel("value decile (0 = cheapest)")
axes[0].set_ylabel("median residual (log)")
axes[0].set_title("Cheap over-predicted, expensive under-predicted")

sample = df.sample(min(6000, len(df)), random_state=42)
axes[1].scatter(sample["log_value"], sample["pred_log"], s=3, alpha=0.2)
lims = [df["log_value"].min(), df["log_value"].max()]
axes[1].plot(lims, lims, color="#c0392b", lw=1)
axes[1].set_xlabel("actual log value")
axes[1].set_ylabel("predicted log value")
axes[1].set_title("Predictions compress towards the middle")
plt.tight_layout()
plt.show()

# %% [markdown]
# The pattern is textbook and it is a direct consequence of honest evaluation. Deprived
# of the neighbourhood's own price level, the model falls back on the population mean.
# It over-predicts the cheapest decile by roughly a factor of two and under-predicts the
# most expensive by a similar margin.

# %% [markdown]
# ## Failure mode 2: property types the roll barely describes

# %%
by_type = (
    df.groupby("property_type", observed=True)
    .agg(
        n=("market_value", "size"),
        median_value=("market_value", "median"),
        median_pct_error=("abs_pct_error", "median"),
        median_residual=("residual", "median"),
    )
    .sort_values("n", ascending=False)
)
by_type.round(3)

# %% [markdown]
# **Farms and vacant land are worst** (median error ~90%), and farms are systematically
# *under*-predicted. This is explicable: an agricultural parcel's value depends on water
# rights, soil, and improvements that the valuation roll does not publish. The model
# sees only land extent and a use category. Commercial and industrial do best, which is
# plausible — those values track floor area, and extent is a better proxy there.

# %% [markdown]
# ## Failure mode 3: geocoding quality
#
# 336 Theewaterskloof properties inherited their parent parcel's centroid rather than
# their own. If position matters, those rows should be measurably worse — and they are.

# %%
df.groupby("location_accuracy", observed=True).agg(
    n=("market_value", "size"),
    median_pct_error=("abs_pct_error", "median"),
).round(3)

# %% [markdown]
# 93% versus 71%. A small, self-consistent check that the geocoding fallback is genuinely
# lower quality, and an argument for surfacing location confidence in any application
# built on this.

# %% [markdown]
# ## Where the errors are, geographically

# %%
fig, axes = plt.subplots(1, 2, figsize=(13, 5))
for ax, (town, group) in zip(axes, df.groupby("municipality", observed=True), strict=False):
    scatter = ax.scatter(
        group["longitude"],
        group["latitude"],
        c=group["residual"].clip(-2, 2),
        cmap="coolwarm",
        s=3,
        vmin=-2,
        vmax=2,
    )
    ax.set_title(f"{town} — residuals")
    ax.set_xlabel("longitude")
    ax.set_ylabel("latitude")
    plt.colorbar(scatter, ax=ax, label="log residual")
plt.tight_layout()
plt.show()

# %% [markdown]
# Errors are spatially clustered rather than scattered, which is the visual signature of
# the same autocorrelation that made random k-fold dishonest. Whole pockets are biased
# in one direction — exactly what you would expect when a model must guess a
# neighbourhood's price level from outside it.

# %% [markdown]
# ## What the model is actually using
#
# SHAP on a model fitted to one spatial fold.

# %%
import lightgbm as lgb
import shap
from app.infrastructure.ml.evaluation.features import NeighbourhoodPriceEncoder
from app.infrastructure.ml.evaluation.harness import _design_matrix
from app.infrastructure.ml.evaluation.splits import spatial_block_kfold

train_idx, test_idx = next(iter(spatial_block_kfold(df, n_splits=5)))
train, test = df.iloc[train_idx], df.iloc[test_idx]

encoder = NeighbourhoodPriceEncoder().fit(train, train["log_value"].to_numpy())
X_train = _design_matrix(train, encoder.transform(train, train["log_value"].to_numpy()))
X_test = _design_matrix(test, encoder.transform(test))[X_train.columns]

model = lgb.LGBMRegressor(n_estimators=400, learning_rate=0.05, random_state=42, verbosity=-1)
model.fit(X_train, train["log_value"].to_numpy())

explainer = shap.TreeExplainer(model)
shap_values = explainer.shap_values(X_test)
shap.summary_plot(shap_values, X_test, plot_type="bar", show=False)
plt.tight_layout()
plt.show()

# %%
importance = (
    pd.DataFrame({"feature": X_test.columns, "mean_abs_shap": np.abs(shap_values).mean(axis=0)})
    .sort_values("mean_abs_shap", ascending=False)
    .reset_index(drop=True)
)
importance.round(4)

# %% [markdown]
# ## Conclusion — what this model should and should not be used for
#
# **Not suitable for:** valuing an individual property, supporting a rates objection,
# lending decisions, or any purpose where a specific number attaches to a specific
# address. A median error of 71% makes that indefensible.
#
# **Defensible for:** comparing broad price levels between neighbourhoods, flagging
# properties whose roll value sits far from what comparable land would suggest, and
# demonstrating the evaluation methodology itself.
#
# **The clearest routes to improvement**, in order of expected value:
#
# 1. **More municipalities.** Two towns cannot support cross-town generalisation; the
#    −2.19 result is as much about n=2 as about the model.
# 2. **Building attributes.** The roll has no floor area, age or condition. Extent alone
#    cannot separate a cottage from a mansion on the same erf.
# 3. **Amenity and terrain features** from the OSM pipeline already in this repository.
# 4. **Drop raw coordinates** in favour of relative geography, so the model has a chance
#    of transferring (measured in notebook 02).
# 5. **Quantile regression** for genuine prediction intervals, so the application can
#    show uncertainty instead of false precision.
#
# See [`docs/ml/model-card.md`](../docs/ml/model-card.md) for the formal statement of
# intended use and limitations.
