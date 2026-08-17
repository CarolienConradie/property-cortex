# Model card — municipal property valuation

**Model**: LightGBM regressor on `log(market value)`
**Version**: 2026-08-17
**Owner**: Property Cortex
**Status**: Research. **Not approved for production valuation of individual properties.**

---

## Summary

Predicts a South African property's municipal market value from its land extent,
use category, location, and the price level of surrounding properties.

The headline finding of this work is methodological rather than predictive: **the
model's apparent accuracy depends almost entirely on how it is evaluated.** Scored
the way most portfolio projects score models, it looks strong (R² 0.89). Scored
honestly — holding out whole neighbourhoods — it is mediocre (R² 0.45). Scored
across towns it is worse than useless (R² −2.19).

The honest numbers are the ones reported here.

---

## Intended use

**Appropriate:**
- Comparing broad price levels between neighbourhoods
- Flagging properties whose roll value diverges sharply from comparable land nearby
- Demonstrating spatial cross-validation methodology
- Research into open municipal valuation data

**Out of scope — do not use for:**
- Valuing an individual property, or any decision attached to a specific address
- Supporting or contesting a municipal rates objection
- Lending, insurance, or investment decisions
- Any municipality other than Oudtshoorn or Theewaterskloof
- Any use where a 71% median error would cause harm

A median absolute error of **71%** makes individual valuation indefensible. This is
stated first rather than buried, because it is the single most important fact about
the model.

---

## Training data

| | |
|---|---|
| Source | Oudtshoorn and Theewaterskloof municipal valuation rolls, published as open ArcGIS services |
| Records | 34,948 valuations (17,843 + 17,105) |
| Geography | Two Western Cape towns, ~250 km apart, 750 H3 resolution-8 cells |
| Target | `log(market_value)`; raw values span R500 – R209m |
| Roll years | Oudtshoorn 2023, Theewaterskloof 2018/19 |
| Provenance gate | Only rows whose `source` begins `valuation_roll_` are eligible; synthetic seed data is excluded by construction |

Full provenance, including known data defects, is in
[`research/01_data_provenance.ipynb`](../../research/01_data_provenance.ipynb).

### Features

`log(erf size)`, latitude, longitude, property type, rates category, municipality,
and a leave-one-out neighbourhood price level (mean log value of the surrounding
H3 cell, computed from training rows only).

### Personal data

**None is collected.** Both source services expose owner names, and Theewaterskloof
additionally exposes per-property account arrears, indigent status and metered
consumption. The pipeline requests an explicit field allowlist and asserts against a
denylist, so this data never leaves the source server.

---

## Evaluation

Identical model, features and hyperparameters throughout. Only the split and the
neighbourhood encoder change.

| Evaluation | R² | Median abs. error | Interpretation |
|---|---|---|---|
| Leaky features + random k-fold | 0.886 | 16% | The number a careless analysis publishes |
| Correct features + random k-fold | 0.853 | 19% | Still wrong — the split is the larger leak |
| **Correct features + spatial blocks** | **0.450** | **70%** | **Honest: an unseen neighbourhood** |
| Correct features + cross-town | −2.194 | 425% | An unseen town |

Error figures in this table are averaged across folds. Pooled across all
out-of-fold predictions, the spatial-block median error is **71%**; that pooled
figure is the one used in the failure-mode analysis below.

Baselines (cell-median): 0.391 under random k-fold, −0.097 under spatial blocking.
The model beats the baseline under both, so it is doing real work.

**Spatial blocking** holds out whole H3 resolution-6 blocks, so no test property has
a neighbour in training. Random k-fold leaks 100% of test neighbourhoods into
training; spatial blocking leaks none. Method in
[`ml/evaluation/splits.py`](../../src/backend/app/infrastructure/ml/evaluation/splits.py).

A regression test pins spatial-block R² to a band and fails if it drifts within 0.2
of the random-split score, so leakage cannot silently return.

---

## Known failure modes

Measured out-of-fold under spatial blocking. Detail in
[`research/03_model_and_residuals.ipynb`](../../research/03_model_and_residuals.ipynb).

| Failure | Evidence |
|---|---|
| **Regression to the mean** — the dominant error | Over-predicts the cheapest decile by ~2×, under-predicts the most expensive by ~3× |
| **Farms and vacant land** | Median error ~90%; farms systematically under-valued (value depends on water rights and improvements the roll does not publish) |
| **Approximate geocoding** | The 336 properties placed at a parent parcel's centroid have 93% median error vs 71% overall |
| **No cross-town transfer** | R² −2.19. Partly genuine distribution shift, partly raw coordinates: dropping lat/lon lifts cross-town R² to −0.757 at a cost of only 0.011 on spatial-block R² |
| **Spatially clustered residuals** | Whole pockets biased in one direction — the signature of the autocorrelation that makes random k-fold dishonest |

---

## Limitations

1. **Two municipalities.** Cross-town results are as much about n=2 as about the model.
2. **One roll year per town.** No temporal holdout is possible, so nothing here
   measures how the model ages. This was a planned part of the analysis that the
   data could not support.
3. **No building attributes.** The rolls carry land extent and use category only —
   no floor area, age, or condition. Extent alone cannot separate a cottage from a
   mansion on the same erf.
4. **Municipal values are not market prices.** A roll value is an administrative
   estimate for rating, produced on a mass-valuation basis. It correlates with
   market price but is not the same quantity.
5. **Valuation dates differ** between the two towns (2023 vs 2018/19), which
   confounds part of the cross-town comparison with five years of price movement.

---

## Ethical considerations

- **Rates are levied on these values.** A model that systematically under-predicts
  low-value properties could, if misused, support inequitable rating. The measured
  bias runs the other way (cheap properties over-predicted), but either direction is
  a reason this model must not inform rating decisions.
- **No personal data** is ingested, stored, or served.
- **Municipal data is public**, but aggregating it invites re-identification of
  owners through other sources. Owner names are deliberately excluded to avoid
  building that capability.

---

## Reproducing

```bash
PYTHONPATH=src/backend python -m pytest tests/test_ml_evaluation.py -m integration
```

Then run the notebooks in `research/` in order. The evaluation table is produced by
`run_evaluation()` in
[`ml/evaluation/harness.py`](../../src/backend/app/infrastructure/ml/evaluation/harness.py).

---

## Serving

The API serves **the same estimator that `ml/evaluation` scores**, so the application
and this card cannot drift apart.

| | |
|---|---|
| Endpoint | `GET /api/v1/ml/valuation/{property_id}` |
| Artifact | `data/models/valuation_serving.joblib` |
| Rebuild | `PYTHONPATH=src/backend python scripts/train_valuation_model.py` |
| UI | "How the model valued this property" on the property page |

Three properties of the serving path are deliberate:

1. **Honest metrics travel with every prediction.** The response embeds the
   spatial-CV R² and the 71% median error, and the UI renders them as a warning
   beside the estimate. A point estimate of this quality must never be shown bare.
2. **Leave-one-out is preserved at serve time.** A property that was in training has
   its own value excluded from the neighbourhood feature used to explain it —
   otherwise the explanation would partly be the property explaining itself. The
   response reports this as `neighbourhood_leave_one_out`.
3. **Contributions are multiplicative, not additive.** The model is fitted on
   `log(value)`, so SHAP values add in log space and *multiply* in rand. The UI shows
   each feature as a multiplier (×1.41, ×0.79) rather than a rand amount, because a
   rand-additive waterfall would misstate the model.

The legacy `PredictionService` is unchanged and still reads the `feature_store`
table. That path cannot serve roll properties — the rolls carry land extent and use
category, not bedrooms and amenity distances — and is left in place only for the
synthetic demo dataset.
