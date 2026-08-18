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
# # 2 — Your cross-validation is lying to you
#
# This is the centrepiece of the project.
#
# One model. One feature set. One dataset of 34,948 real municipal valuations. The only
# thing that changes between the rows of the final table is **how the data is divided**
# and **how the neighbourhood feature is built**.
#
# The answer moves from an R² of 0.89 to 0.47, and then to −0.48.

# %%
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from app.infrastructure.db.base import SessionLocal
from app.infrastructure.ml.evaluation import load_evaluation_frame, run_evaluation
from app.infrastructure.ml.evaluation.splits import random_kfold, spatial_block_kfold, to_block

warnings.filterwarnings("ignore")
pd.set_option("display.width", 200)

db = SessionLocal()
df = load_evaluation_frame(db)
len(df)

# %% [markdown]
# ## Why random k-fold is the wrong tool here
#
# Property values are spatially autocorrelated: two erven on the same street are
# near-duplicates. Random k-fold puts one in training and its neighbour in test, so the
# model is scored on rows it has effectively already seen.
#
# The damage is easy to quantify. Under random k-fold, essentially every test
# neighbourhood is also present in training.


# %%
def block_overlap(splitter):
    rows = []
    for i, (train_idx, test_idx) in enumerate(splitter):
        train_blocks = {to_block(c) for c in df.iloc[train_idx]["h3_8"]}
        test_blocks = {to_block(c) for c in df.iloc[test_idx]["h3_8"]}
        shared = train_blocks & test_blocks
        rows.append(
            {
                "fold": i,
                "test_blocks": len(test_blocks),
                "also_in_training": len(shared),
                "pct_leaked": round(100 * len(shared) / max(len(test_blocks), 1), 1),
            }
        )
    return pd.DataFrame(rows)


print("random k-fold:")
print(block_overlap(random_kfold(df, n_splits=5)).to_string(index=False))
print("\nspatial block CV:")
print(block_overlap(spatial_block_kfold(df, n_splits=5)).to_string(index=False))

# %% [markdown]
# Under random k-fold, **100% of test neighbourhoods also appear in training**. Under
# spatial blocking, none do. The model is being asked a genuinely different question.

# %% [markdown]
# ## The second leak: the feature itself
#
# "What are properties around here worth?" is the strongest predictor available, and the
# easiest to compute wrongly. Two mistakes are routine:
#
# 1. Computing neighbourhood averages over the whole dataset **before** splitting, so
#    every test row contributes to a feature used to predict itself.
# 2. Including the property in its own neighbourhood average, making the feature a
#    partial copy of the target.
#
# `NeighbourhoodPriceEncoder` is a scikit-learn transformer, so it can only be fitted on
# a training fold, and it uses leave-one-out means within that fold. The demonstration
# below is the decisive test: change the test targets, and a correct encoder produces
# identical features.

# %%
from app.infrastructure.ml.evaluation.features import (
    NeighbourhoodPriceEncoder,
    leaky_neighbourhood_feature,
)

train, test = df.iloc[:20000], df.iloc[20000:].copy()
encoder = NeighbourhoodPriceEncoder().fit(train, train["log_value"].to_numpy())

before = encoder.transform(test)["neighbourhood_log_value"].to_numpy()
test_tampered = test.copy()
test_tampered["log_value"] += 100
after = encoder.transform(test_tampered)["neighbourhood_log_value"].to_numpy()
print(
    f"correct encoder — identical after tampering with test targets: {np.allclose(before, after)}"
)

leaky_before = leaky_neighbourhood_feature(df, df["log_value"].to_numpy()).to_numpy()
leaky_after = leaky_neighbourhood_feature(df, df["log_value"].to_numpy() + 100).to_numpy()
print(f"leaky version   — identical after tampering: {np.allclose(leaky_before, leaky_after)}")

# %% [markdown]
# ## The table
#
# Same LightGBM, same hyperparameters, same features. Only the split and the encoder
# change. This takes a few minutes.

# %%
report, _ = run_evaluation(db, n_splits=5, df=df)
results = report.to_frame()
results.round(4)

# %%
headline = (
    results[results["model"].str.startswith("lightgbm")]
    .set_index(["model", "strategy"])["r2"]
    .round(3)
)
headline

# %% [markdown]
# | What was measured | R² | What it actually means |
# |---|---|---|
# | Leaky features + random k-fold | **0.887** | The number a careless analysis publishes |
# | Correct features + random k-fold | **0.860** | Still wrong — the split is the bigger leak |
# | Correct features + spatial blocking | **0.469** | Honest: performance in an unseen neighbourhood |
# | Correct features + cross-town | **−0.484** | Worse than predicting the mean, in an unseen town |
#
# **The naive number is roughly double the honest one.** Both leaks matter, but the
# split dominates: fixing only the feature moves R² from 0.887 to 0.860, while holding
# out whole neighbourhoods moves it to 0.469.

# %%
fig, ax = plt.subplots(figsize=(9, 4.5))
order = [
    ("lightgbm_leaky_features", "random_kfold", "leaky features\n+ random k-fold"),
    ("lightgbm", "random_kfold", "correct features\n+ random k-fold"),
    ("lightgbm", "spatial_block", "correct features\n+ spatial blocks"),
    ("lightgbm", "cross_town", "correct features\n+ cross-town"),
]
labels = [lbl for _, _, lbl in order]
values = [headline.get((m, s), np.nan) for m, s, _ in order]
colours = ["#c0392b", "#e67e22", "#27ae60", "#2c3e50"]
bars = ax.bar(labels, values, color=colours)
ax.axhline(0, color="black", lw=0.8)
ax.set_ylabel("R² (log value)")
ax.set_title("The same model, evaluated four ways")
for bar, value in zip(bars, values, strict=False):
    ax.text(
        bar.get_x() + bar.get_width() / 2,
        value + (0.05 if value > 0 else -0.15),
        f"{value:.3f}",
        ha="center",
        fontweight="bold",
    )
plt.tight_layout()
plt.show()

# %% [markdown]
# ## Does the model beat a trivial baseline?
#
# A gradient booster that cannot beat "the median value of this H3 cell" is not earning
# its complexity. Worth checking honestly.

# %%
comparison = results.pivot_table(index="strategy", columns="model", values="r2").round(3)
comparison

# %% [markdown]
# LightGBM beats the cell-median baseline under both random k-fold (0.860 vs 0.391) and
# spatial blocking (0.469 vs −0.097), so the model is doing real work. Note that the
# baseline itself goes *negative* under spatial blocking — when you have never seen a
# neighbourhood, its median is not available to you either.

# %% [markdown]
# ## Why cross-town is still negative
#
# −0.48 means a model trained on Oudtshoorn still does worse than guessing the mean
# when applied to Theewaterskloof — though far less badly than the −2.19 an earlier
# feature set produced. Two causes, worth separating:
#
# 1. **Genuine distribution shift.** The towns have different value distributions and
#    different housing stock, and their rolls are five years apart.
# 2. **A modelling choice, now fixed.** Raw latitude and longitude used to be in the
#    feature set. A tree that splits on latitude learns nothing transferable when the
#    test town sits at entirely different coordinates. Replacing them with distances to
#    OpenStreetMap amenities — which mean the same thing in both towns — is what closed
#    most of the gap.
#
# The ablation below measures that rather than assuming it.

# %%
from app.infrastructure.ml.evaluation import harness

original = list(harness.NUMERIC_FEATURES)
try:
    harness.NUMERIC_FEATURES = ["log_erf_size"]  # drop raw coordinates
    no_coords, _ = run_evaluation(db, n_splits=5, df=df)
finally:
    harness.NUMERIC_FEATURES = original

no_coords_r2 = no_coords.to_frame().set_index(["model", "strategy"])["r2"].loc["lightgbm"].round(3)
pd.DataFrame(
    {
        "with raw lat/lon": headline.loc["lightgbm"],
        "without raw lat/lon": no_coords_r2,
    }
).round(3)

# %% [markdown]
# ## Conclusion
#
# The honest number for this model, on unseen neighbourhoods, is **R² ≈ 0.47**, and it
# still does not transfer across towns.
#
# Note what the ablation does *not* show: the amenity features do not measurably improve
# the in-town score. Spatial-block fold standard deviation is 0.15–0.40, so the move from
# 0.450 to 0.469 is inside the noise and should not be claimed as a win. What they do
# change, unambiguously, is transfer: −2.19 to −0.48. That is a much less impressive claim than 0.886, and
# it is the only one that is true.
#
# The practical lesson generalises well beyond property data: **if your rows have
# geography, time, or any grouping structure, a random split measures memorisation, not
# generalisation.** Report the number you would get in deployment.
#
# Next: [03 — where the model fails](03_model_and_residuals.ipynb).
