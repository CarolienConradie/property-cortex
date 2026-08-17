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
# # 1 — Where the data comes from, and what is wrong with it
#
# Every number in this project rests on one question: **is the target variable real?**
#
# It was not, until recently. The valuation model in this repository was trained on
# properties invented by `scripts/seed.py` using `random.uniform` and `random.choice`.
# A model fitted to a random generator learns the generator, and every metric it
# reports is meaningless. This notebook establishes what replaced it, and is honest
# about what is still broken.

# %%
import warnings

import numpy as np
import pandas as pd
from app.infrastructure.db.base import SessionLocal
from app.infrastructure.ml.evaluation import load_evaluation_frame
from sqlalchemy import text

warnings.filterwarnings("ignore")
pd.set_option("display.width", 160)

db = SessionLocal()
df = load_evaluation_frame(db)
print(f"{len(df):,} valuations across {df['municipality'].nunique()} municipalities")

# %% [markdown]
# ## The sources
#
# Both are open ArcGIS services published by the municipalities themselves. They were
# found by searching the ArcGIS Online catalogue, not by guessing hostnames — the two
# sources the codebase originally targeted are both dead ends:
#
# | Municipality | Status |
# |---|---|
# | City of Cape Town | No public market-value layer. The GV2025 site is ASP.NET WebForms; citymaps exposes zoning geometry with no value field. A paid licence is the only route. |
# | George | `CONSOLIDATED_VALUATION_ROLL` no longer exists — the server returns "Service not started" and no valuation layer remains in its catalogue. |
# | **Oudtshoorn** | **Live.** Values and geometry on one layer. |
# | **Theewaterskloof** | **Live.** Values in a table, geometry in a separate cadastral layer, joined on the 21-digit SG code. |

# %%
summary = (
    df.groupby("municipality", observed=True)
    .agg(
        properties=("market_value", "size"),
        median=("market_value", "median"),
        mean=("market_value", "mean"),
        minimum=("market_value", "min"),
        maximum=("market_value", "max"),
        h3_cells=("h3_8", "nunique"),
    )
    .round(0)
)
summary

# %% [markdown]
# ## What the synthetic data claimed
#
# The seed rows are still in the database under the source `municipal_valuation`, which
# makes a useful comparison. They are excluded from training by a provenance filter
# (`source LIKE 'valuation_roll_%'`), and this is why that filter exists.

# %%
comparison = pd.read_sql(
    text(
        """
    SELECT
        CASE WHEN source LIKE 'valuation_roll_%' THEN 'real (municipal roll)'
             ELSE 'synthetic (seed.py)' END AS provenance,
        count(*) AS n,
        round(percentile_cont(0.5) WITHIN GROUP (ORDER BY market_value)) AS median_value,
        round(min(market_value)) AS min_value,
        round(max(market_value)) AS max_value
    FROM property_valuations
    GROUP BY 1
    """
    ),
    db.bind,
)
comparison

# %% [markdown]
# The synthetic median is roughly **sixteen times** the real one. The model was being
# trained on a world where the typical Oudtshoorn property is worth several million
# rand. Nothing learned from that transfers to the real roll.

# %% [markdown]
# ## Distribution of real values
#
# Values span five orders of magnitude, from R500 to R209m, which is why the model is
# fitted on `log(value)` throughout.

# %%
import matplotlib.pyplot as plt

fig, axes = plt.subplots(1, 2, figsize=(12, 4))
for town, group in df.groupby("municipality", observed=True):
    axes[0].hist(np.log10(group["market_value"]), bins=60, alpha=0.6, label=town)
axes[0].set_xlabel("log10(market value, rand)")
axes[0].set_ylabel("properties")
axes[0].set_title("Value distribution is heavily skewed")
axes[0].legend()

axes[1].scatter(
    df["longitude"], df["latitude"], s=1, c=np.log10(df["market_value"]), cmap="viridis"
)
axes[1].set_xlabel("longitude")
axes[1].set_ylabel("latitude")
axes[1].set_title("Two spatially separate towns")
plt.tight_layout()
plt.show()

# %% [markdown]
# The right-hand panel matters for what follows. The data is two tight clusters ~250 km
# apart, and within each cluster properties are densely packed. That is the spatial
# autocorrelation that makes random cross-validation dishonest.

# %% [markdown]
# ## Known data problems
#
# These are real defects, not rounding. They are listed here rather than quietly cleaned
# away, because a reader should be able to judge how much to trust the model.

# %%
issues = pd.DataFrame(
    [
        (
            "Mixed units in extent column",
            "Oudtshoorn",
            "Agricultural parcels appear at both 221 m² and 23,357,213 m². 62 implausible values nulled at ingest.",
        ),
        (
            "Multi-polygon parcels",
            "Oudtshoorn",
            "One legal property returns one identical row per polygon. 762 rows merged to the mean position.",
        ),
        (
            "Sectional title double-count",
            "Theewaterskloof",
            "Schemes published both as the whole building and as units. Parent dropped where units exist; unit numbers rebuilt into distinct SG codes.",
        ),
        (
            "Ungeocodable rows",
            "Theewaterskloof",
            "1,679 valued rows had no matching cadastral geometry and were dropped; 460 more had no SG code.",
        ),
        (
            "Approximate geocoding",
            "Theewaterskloof",
            "336 properties inherit their parent parcel's centroid rather than their own.",
        ),
        (
            "Single roll year",
            "both",
            "One valuation date per municipality, so no temporal holdout is possible. This is a real limitation of the analysis.",
        ),
        (
            "No sales, no dwelling attributes",
            "both",
            "Rolls carry land extent and use category only — no bedrooms, floor area, or condition.",
        ),
    ],
    columns=["issue", "source", "detail"],
)
issues.style.set_properties(**{"text-align": "left"})

# %%
print("Geocoding quality:")
print(
    pd.read_sql(
        text(
            """
        SELECT p.location_accuracy, count(*) AS n
        FROM properties p JOIN property_valuations v ON v.property_id = p.id
        WHERE v.source LIKE 'valuation_roll_%'
        GROUP BY 1 ORDER BY 2 DESC
        """
        ),
        db.bind,
    )
)

# %% [markdown]
# ## What is deliberately not collected
#
# Both services expose owner names, and Theewaterskloof's layer 30 additionally exposes
# per-property account arrears, indigent status and metered water and electricity
# consumption.
#
# **None of it is requested.** The pipeline uses an explicit field allowlist, backed by
# a denylist assertion that raises if a future edit adds a matching column name. Owner
# and account data never leaves the source server. A valuation model does not need it,
# and it does not belong in a public repository.

# %%
from app.infrastructure.pipelines.valuation_roll import (
    DENIED_FIELD_TOKENS,
    MUNICIPALITIES,
    _assert_fields_permitted,
)

for name, config in MUNICIPALITIES.items():
    print(f"{name}: {sorted(set(config['fields'].values()))}")
print(f"\ndenied tokens: {DENIED_FIELD_TOKENS}")

try:
    _assert_fields_permitted(["Full_Names_of_Owner_s_"])
except ValueError as exc:
    print(f"\nguard works — {exc}")

# %% [markdown]
# ## Conclusion
#
# 34,948 real municipal valuations across two Western Cape towns, geocoded, deduplicated
# and free of personal data. Enough to model, with three limitations that shape
# everything downstream: **one roll year**, **no dwelling attributes**, and **only two
# towns**.
#
# Next: [02 — leakage and evaluation](02_leakage_and_evaluation.ipynb).
