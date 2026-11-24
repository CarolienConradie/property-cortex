# Model card — property valuation (South Africa and United Kingdom)

**Models**: two LightGBM regressors on `log(value)`, one per country
**Version**: 2026-11-22 — prediction intervals conformalised; see *Prediction intervals*.
Earlier metrics carry their own dates, and the UK interval figure this supersedes
(0.6407) is kept beside the new one.
**Owner**: Property Cortex
**Status**: Research. **Not approved for production valuation of individual properties.**

---

## Summary

Two separate models, because the two countries predict **different quantities**:

| | South Africa | United Kingdom |
|---|---|---|
| Target | Municipal market value (a rating estimate) | Recorded sale price (what someone paid) |
| Source | Four Western Cape valuation rolls | HM Land Registry Price Paid |
| Rows | 89,837 market-valued (of 96,395) | 2,000,006 sampled from 2,571,275 sales in 16 districts |
| Time span | One roll year per municipality | 1995–2026 |

They are never trained together, never averaged, and never shown under one heading.
A municipal valuation and a sale price are not interchangeable, and a model scored
on one says nothing about the other.

The headline finding of this work is methodological rather than predictive: **a
model's apparent accuracy depends almost entirely on how it is evaluated.** Scored
the way most portfolio projects score models, both look strong (R² 0.84–0.86).
Scored honestly — holding out whole neighbourhoods — South Africa's is mediocre (R² 0.50)
and the UK's moderate (0.68). Scored across towns or districts, both fall close to zero
(0.05 and 0.18, with fold spreads of ±0.26 and ±0.47).

The honest numbers are the ones reported here.

### The UK model lost to a one-line baseline, and why

Its first evaluation scored **0.124** under spatial blocking against **0.264** for a
"median price of this H3 cell" baseline. Price Paid spans thirty years of nominal
prices and the feature set had no notion of *when* a sale happened, so the model was
being asked to reconcile a 1996 and a 2024 price for the same house. Adding
`sale_year` moved it to **0.431** against the baseline's 0.319, and build form and tenure
(below) to **0.679** against 0.223.

The baseline is reported alongside every model for exactly this reason. A gradient
booster that cannot beat a one-line median is a finding, not an embarrassment to
hide — and without the baseline in the report it would have gone unnoticed.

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
- Any municipality or district outside the sixteen UK districts and four South
  African municipalities listed in [docs/datasets/](../datasets/README.md)
- Any use where a 26–61% median error would cause harm

A median absolute error of **61% (ZA)** and **26% (GB)** makes individual valuation
indefensible. This is stated first rather than buried, because it is the single most
important fact about both models.

### How the recommender uses this

The preference recommender at `/recommend` scores "is this cheap for what it is?" as
the ratio of a fair-value estimate to the recorded price. That estimate is this model.

It used to be the H3-cell median of same-type properties, chosen when the cell median
outscored the trained model under spatial cross-validation on UK data. With build form
and tenure that stopped being true, so the reference was measured again — this time
the way the recommender actually uses it — and switched.

**The recommender prices its own training rows.** Every South African candidate is a
roll entry and every UK candidate a recent sale, so a single model fitted on everything
would be asked to price properties it had memorised, and would call each one roughly
fairly priced. Instead each country has five models fitted on folds grouped by
property (`crc32(property_id) % 5`), and a candidate is always priced by the model
whose fold it belongs to — one that never saw it. Grouping by property rather than
sale stops a UK model that trained on an address's 2021 sale from pricing its 2024
sale. Spatial blocking is not needed here: the recommender prices properties inside
neighbourhoods the data covers, so the question is "does the model know this
property", not "does it know this area".

Both references were held out from the property being priced (the cell median built
from the other four folds only):

| | Median error | Within ±20% | Log R² | Flagged implausible (estimate > 2× price) |
|---|---|---|---|---|
| **GB** model (600,008 sales since Sept 2021) | **16.9%** | **56.9%** | **0.760** | **1.9%** |
| GB cell median | 23.2% | 44.5% | 0.553 | 3.5% |
| **ZA** model (89,837 market-scope valuations) | 19.3% | 51.3% | **0.854** | **4.3%** |
| ZA cell median | **16.8%** | **55.0%** | 0.676 | 6.4% |

The UK result is unambiguous. South Africa's is not: the cell median's *typical* error
is lower, because roll values are themselves mass appraisals that move in lockstep
within a block. South Africa was switched anyway, because the recommender does not act
on the typical property — it surfaces the extremes. Among the 2,000 candidates each
reference calls the best value, the model's median error is 85% against the cell
median's 112%, and it flags a third fewer properties as implausibly cheap.

These figures are **not** comparable to the spatial-CV numbers above. They answer an
easier question — a property whose neighbours the model has seen — which is the
question the recommender asks. Unlike the evaluated UK model, the UK bundle is trained
on every district, because the recommender searches all of England and Wales. The
served bundles carry their own held-out figures (GB trained on 2,000,000 sales sampled
from the 3.68m since September 2021: 16.5% median error, log R² 0.771; ZA: 19.3%,
0.854), and every recommendation response returns them under
`scoring.fair_value_model`.

Administrative parcels (see *Scope: market property only*) are dropped from the
candidate set: the model is not trained on them, and nobody can buy them. If a bundle
has not been built the endpoint returns 503 rather than falling back to a cruder
reference.

---

## Training data

| | |
|---|---|
| Source | ZA: Mossel Bay, Hessequa, Oudtshoorn and Theewaterskloof valuation rolls (open ArcGIS services). GB: HM Land Registry Price Paid (Open Government Licence v3.0) |
| Records | 76,520 valuations (41,572 + 17,843 + 17,105) |
| Geography | Three Western Cape towns spanning ~300 km |
| Target | `log(market_value)`; raw values span R500 – R388m |
| Roll years | Mossel Bay 2022, Oudtshoorn 2023, Theewaterskloof 2018/19 |
| Provenance gate | Only rows whose `source` begins `valuation_roll_` are eligible; synthetic seed data is excluded by construction |

Full provenance, including known data defects, is in
[`research/01_data_provenance.ipynb`](../../research/01_data_provenance.ipynb).

### Features

`log(erf size)`, property type, rates category, municipality, use class,
development state, a leave-one-out neighbourhood price level (mean log value of the surrounding H3 cell, computed
from training rows only), and twelve OpenStreetMap amenity features: log distance
to the nearest education, health, retail, food, recreation, transport, finance,
safety and community amenity, distance to the nearest of any kind, and counts
within 1 km and 2 km.

**Use class and development state** are the rates category read in one vocabulary
across all four rolls. Each municipality names its categories differently —
Hessequa codes `RESIMP`/`RESVAC`, Mossel Bay writes `VACANT LAND - RESIDENTIAL`,
Theewaterskloof `Residential Vacant` — so "residential, built on" was four
unrelated labels and nothing learned from one town's wording applied to another's.
Mapping them onto a shared use class (residential, agricultural, business,
industrial, municipal, public service, community, protected, unregistered) and a
development state (vacant, improved, unknown) raised spatial-block R² from 0.400
to 0.416 and cross-town R² from 0.151 to 0.200, measured across three seeds on all
parcels, before the scoping described under Evaluation.
`improved` is stated outright by Hessequa's codes and inferred for the long-form
rolls, which each carry a separate vacant category for those uses. See
[`ml/evaluation/roll_categories.py`](../../src/backend/app/infrastructure/ml/evaluation/roll_categories.py).

**Building features** come from Google Open Buildings footprints (CC BY 4.0 / ODbL)
inside each parcel's cadastral outline: the number of buildings, their total and
largest footprint, and the share of the plot they cover. A footprint belongs to the
parcel its centre falls inside. The rolls describe land only, so this is the model's
first information about what stands on a plot — and it is the largest single
improvement measured in this project: median error fell 6.1–7.0 points and spatial-block
R² rose 0.100–0.128 at each of three seeds, on identical rows and folds. The gain
lands at both ends of the market, where the model was worst: 15–39 points in the four
cheapest deciles, 9–15 in the three dearest, almost nothing in the middle.

The footprints are checked against something they never saw: 85% of residential plots
the roll rates as improved show a building, against 15% of those it rates as vacant, and
footprint area tracks roll value with a Spearman correlation of 0.76. They are not clean.
Features are built at the tile's 80%-precision confidence floor, because its published
90% floor keeps 1,145 buildings of 3.29 million; so perhaps one detection in five is not
a building. Oudtshoorn has no parcel outlines at all — its ArcGIS service was emptied in
August 2026 — so its 17,843 properties reach the model with these features missing,
deliberately unimputed. Its error still fell, by 6–13 points across seeds. See
[`docs/datasets/open-buildings.md`](../datasets/open-buildings.md).

**Raw latitude and longitude are deliberately excluded.** A tree that splits on
latitude learns nothing transferable when the test town sits at different
coordinates. Amenity distances carry the same "where is this" information in a
form that transfers — 500 m from a school means the same thing in both towns.

| Feature set | random k-fold | spatial block | cross-town |
|---|---:|---:|---:|
| erf + lat/lon | 0.792 | 0.454 | −0.257 |
| erf + lat/lon + amenities | 0.806 | 0.457 | **−0.037** |
| **erf + amenities, no lat/lon** (current) | 0.801 | **0.484** | −0.143 |

**This table reversed when a third municipality was added.** At two towns, raw
coordinates were unambiguously harmful to transfer and dropping them lifted
cross-town R² from −2.194 to −0.484. At three towns they are *better* for
cross-town (−0.037 vs −0.143) — with more of the coordinate space covered, a
latitude split starts to generalise — while still being worse for the primary
in-town metric (0.457 vs 0.484).

The current feature set optimises **spatial block**, the metric that matches the
realistic deployment case: predicting in an unseen neighbourhood of a town the
model has data for. That choice is a trade-off, not a free win, and is worth
revisiting again at five or ten municipalities.

**UK: build form, tenure and new build.** Every Price Paid record states whether the home
is detached, semi-detached, terraced or a flat, whether it was sold freehold or
leasehold, and whether it was a new build. The national loader read all three and
stored none, collapsing detached, semi-detached and terraced into "house" on the theory
that the model would learn the difference from price — which is the target, so it
never could. They were recovered by re-staging the source file (99.99% of sales
matched; see migration 022) and are UK-only features.

Measured on an identical 600,000-sale stratified sample of the sixteen districts, with
fixed folds, at three seeds:

| | Spatial-block R² | Median error | Cross-district R² (seed 42) |
|---|---:|---:|---:|
| Without | 0.578–0.582 | 31.4–31.5% | −0.041 |
| With | 0.674 | 26.2–26.3% | 0.161 |

The gain is where the old label hid the most: detached homes 35.6% → 25.8% error,
terraced 38.4% → 29.0%, semi-detached 24.7% → 23.0%, flats — already separate — 28.9% →
28.1%. The published UK figures moved further, from 0.431 to 0.679, because the
evaluated districts also grew from 931,898 to 2,571,275 sales between reports; roughly
0.15 of that R² came with the larger dataset, and 0.09–0.10 from these features.

### Personal data

**None is collected.** Oudtshoorn and Theewaterskloof expose owner names, and
Theewaterskloof additionally exposes per-property account arrears, indigent status
and metered consumption. (Mossel Bay publishes no owner column at all.) The pipeline requests an explicit field allowlist and asserts against a
denylist, so this data never leaves the source server.

---

## Evaluation

Identical model, features and hyperparameters throughout. Only the split and the
neighbourhood encoder change.

| Evaluation | R² | Median abs. error | Interpretation |
|---|---|---|---|
| Leaky features + random k-fold | 0.874 ±0.009 | 18% | The number a careless analysis publishes |
| Correct features + random k-fold | 0.855 ±0.009 | 20% | Still wrong — the split is the larger leak |
| **Correct features + spatial blocks** | **0.497** ±0.122 | **61%** | **Honest: an unseen neighbourhood** |
| Correct features + cross-town | 0.053 ±0.258 | 138% | An unseen town (4 leave-one-town-out folds) |

Error figures in this table are averaged across folds. Pooled across all
out-of-fold predictions, the spatial-block median error is **62%**; that pooled
figure is the one used in the failure-mode analysis below.

Baselines (cell-median): 0.572 under random k-fold, −0.155 under spatial blocking.

### Scope: market property only

The table is scored on 89,837 market-valued properties. 6,558 administrative parcels —
municipal, public-service, unregistered and protected land — are excluded, by what the
property *is* rather than by how cheap it is. Their roll values sit at a median of
R1,000–R25,000, with up to 53% under R5,000: administrative figures, not prices. A price
floor was rejected because it would also cut ~6,000 genuinely low-value residential
stands (median R35,000), which are exactly the properties the model is worst at.

Scoping a target is how an evaluation starts to flatter itself, so the decomposition is
published in `evaluation_report.json` under `scope`, from the same run:

| Model | Scored on | Median error | Pooled R² |
|---|---|---:|---:|
| Trained on all parcels | all 96,395 parcels | 69.8% | 0.489 |
| Trained on all parcels | the 89,837 market rows | 68.4% | 0.402 |
| Trained on all parcels | the 6,558 administrative rows | 86.6% | — |
| **Trained on market property** | **the 89,837 market rows** | **62.4%** | **0.525** |

Rows two and four score the same properties, so the gap between them — 6.0 points of
median error and 0.123 of R² — is what excluding nominal values from *training* bought.
The gap between rows one and two is pure denominator: no model changed.

That gap was 1.9 points before building features were added, and held at each of three
seeds (1.4–1.9) then. It has roughly tripled since, in this single-seed report. A likely
reason is that municipal and unregistered land often carries buildings alongside a
nominal value, which teaches exactly the new features that buildings can mean cheap —
but that is an explanation, not a measurement, and the three-seed check has not been
repeated with building features.

One consequence to read carefully. Scoping alone lowered fold-averaged spatial-block R²
(0.416 to 0.386, before building features) though the model improved: administrative
parcels widen the target's variance (3.21 against 2.56 in log space), and R² over a wider
target is higher for the same quality of model. Cross-town R² has a fold spread of
±0.26 — it moved 0.130 → 0.053 with building features at this seed, but ranged
0.086–0.239 across three seeds — so it is reported, not interpreted.

The served model is trained on this scope, and `/ml/valuation/{id}` refuses an
administrative parcel with a 422 rather than extrapolating to property it never saw.
The model beats the baseline under both, so it is doing real work.

**Spatial blocking** holds out whole H3 resolution-6 blocks, so no test property has
a neighbour in training. Random k-fold leaks 100% of test neighbourhoods into
training; spatial blocking leaks none. Method in
[`ml/evaluation/splits.py`](../../src/backend/app/infrastructure/ml/evaluation/splits.py).

Two regression tests stop leakage returning silently. In CI, on a synthetic frame
built to reward leakage, the spatial-block score must stay at least 0.2 below the
random-split one. On the real data, an opt-in test (`PROPERTY_CORTEX_REAL_DB=1`)
re-runs the published spatial-block evaluation — the same sixteen districts and five
folds, read from the report — and fails if R² moves more than 0.08 from the published
0.679 or comes within 0.1 of the random-split 0.836. It does not run in CI, which has
no copy of the 29.6m-row database.

### Tried and not shipped: a nearest-neighbour price feature

The neighbourhood price encoder falls back from H3-8 to H3-7, H3-6 and then the town
mean. Spatial blocking holds out whole H3-6 blocks, so a held-out property has no
training rows in any of its own cells. Measured: **100% of spatial-block test rows get
the town mean, while 95% of training rows get their own H3-8 cell.** The model learns
from a street-level price signal and is tested with a town-level one.

The obvious fix is a distance-weighted mean of the ten nearest *training* properties,
which crosses the block boundary. It was built, leakage-tested and measured on
identical rows and folds at three seeds, and it is not in the model:

| Training rows' neighbours | Spatial R² | Cross-town R² | Median error |
|---|---:|---:|---:|
| No nearest-neighbour feature (shipped) | 0.485 | 0.157 | 62.2% |
| Everything except the row itself | **0.176** | 0.078 | 63.0% |
| Only rows outside the row's own H3-6 block | 0.485 | 0.063 | 60.3% |

The middle row is the finding worth keeping. Leave-one-out looks correct — no row sees
its own price — and it collapsed honest R² from 0.485 to 0.176. Its training rows'
neighbours sat a median **38 m** away and its test rows' neighbours **1,401 m** away,
so the model learned to trust a signal the test set never supplies. It is the same
train/test mismatch spatial blocking exists to expose, rebuilt inside a feature, and it
would have looked fine under random k-fold.

Excluding each training row's own block matched the distances (1,617 m against 1,401 m)
and fixed the collapse, but bought little: median error improved 1.0–2.8 points at every
seed, spatial R² did not move, cross-town R² fell at every seed, and the leaky-split
score rose from 0.874 to 0.907, widening the naive number without improving the honest
one. Building footprints, added first, had already given the model much of what a local
price level would. Revisit if more municipalities make cross-town validation less noisy.

---

## Holding out time

Every evaluation above holds out **space** — a neighbourhood, a district. None held
out **time**, so all of them describe a model predicting an unseen area *in the same
period*. That is not the question the application is asked. A buyer wants today's
price, and today is always after the last row the model was fitted on.

The fifth strategy is a rolling origin: train on every sale before a year, test on
that year, five times, over the sixteen districts and 2,000,006 sales. The window
expands rather than slides, because that is what a deployment would do. The final
year is held back — Price Paid registers a sale weeks to months after it completes,
so the newest year is always partial, and
[`last_complete_year`](../../src/backend/app/infrastructure/ml/evaluation/splits.py)
finds it from the row counts rather than from the calendar.

### It is not the hardest split, and saying so is the point

| Evaluation | R² | Median error |
|---|---:|---:|
| Correct features + spatial blocks | 0.679 | 26% |
| Correct features + cross-district | 0.175 | 35% |
| **Correct features + temporal** | **0.731** | **18%** |

Temporal scores *better* than spatial blocking on both. That is not the model doing
well at the hard thing — it is a different question. A temporal fold holds out *when*
and keeps *where*: every test property sits in a neighbourhood the model knows
intimately, which is most of what this model's accuracy comes from. Spatial blocking
removes exactly that.

So the five rows are not a difficulty ranking, and presenting them as one would be the
same error as publishing the random-k-fold number. They are different questions, and
the cell-median baseline makes the point: it scores 0.223 under spatial blocking and
**0.047** here, because a median over thirty years of nominal prices is a poor guess
for any particular year.

### What actually goes wrong is a bias

The aggregate hides it. Per fold:

| Test year | R² | Median error | Bias |
|---|---:|---:|---:|
| 2021 | 0.739 | 18.4% | **−7.0%** |
| 2022 | 0.740 | 18.5% | **−8.4%** |
| 2023 | 0.727 | 18.8% | +0.3% |
| 2024 | 0.725 | 18.4% | −0.0% |
| 2025 | 0.722 | 18.1% | −2.4% |

R² barely moves. The bias does, and it moves with the market: 2021 and 2022 were a
sharp rise and the model ran 7–8% low into both; 2023 and 2024 were broadly flat and
it was unbiased. **A model trained to last year is fine until prices move, and wrong by
roughly however much they moved.** Nothing in the feature set can express a price level
outside the training range.

### Which is why it compounds with the horizon

One model, trained once through 2018, asked about each following year:

| Years ahead | R² | Median error | Bias | Median price vs 2018 |
|---:|---:|---:|---:|---:|
| +1 (2019) | 0.735 | 17.8% | −2.5% | 1.06× |
| +2 (2020) | 0.733 | 19.2% | −6.5% | 1.23× |
| +3 (2021) | 0.682 | 20.9% | −13.2% | 1.35× |
| +4 (2022) | 0.601 | 24.9% | −20.7% | 1.40× |
| +5 (2023) | 0.571 | 25.7% | −19.7% | 1.41× |
| +6 (2024) | 0.547 | 25.9% | −20.1% | 1.44× |
| +7 (2025) | 0.503 | 26.9% | −21.7% | 1.47× |

A one-year-old model is close to its in-period accuracy. A seven-year-old one carries a
22% systematic shortfall and has lost 0.23 of R². The last column is the **median** sale
price against 2018, which conflates price change with a change in what happened to sell
— the reason this project builds a repeat-sales index rather than comparing medians.
Read it for direction, not as a number to subtract from the bias.

The operational conclusion is not a better validation score. It is that **this model has
a shelf life**.

### What the shelf life is, and what is done about it

The curve sets the cadence rather than a guess doing it. Drift passes **5%** between the
first and second year, which makes this an **annual** model. Five per cent is not a
round number picked for comfort: the served interval is conformally calibrated for 80%
coverage around the point estimate, so a systematic bias shifts the whole band and eats
the calibration a spatial holdout paid for.

**There is no automated retraining, and on free infrastructure there cannot be.**
Retraining needs the 19 GB database, which exists on one machine. GitHub Actions cannot
reach it, and every free host that could run PostgreSQL with PostGIS at this size wants
a card on file. Claiming a schedule that does not exist would be the same failure as the
nominal 80% interval that delivered 74%, so what exists instead is:

- `make retrain` — one command, in the order the artifacts depend on each other: the
  evaluation report, then the conformal correction, then the temporal measurement, then
  the model that embeds all three, then the coverage summary. About forty minutes.
- **Every prediction reports its own age.** The response carries `data_through`, how
  many years past that it is being asked to reach, and the drift the temporal evaluation
  measures at that distance. Past 5% the property page says the estimate is likely too
  low and that the interval is shifted with it.

Age is measured against the **data**, not the fit: a model refitted today on sales
ending in 2024 is two years stale in the way that matters, and a check reading the fit
date would call it new. A model with no temporal evaluation reports `stale: null` rather
than `false` — unmeasured is not the same as fresh. See
[`ml/serving/staleness.py`](../../src/backend/app/infrastructure/ml/serving/staleness.py).

### `sale_year` is the feature that cannot survive this split, and removing it is worse

`sale_year` is in the model, and a gradient-boosted tree cannot split past the largest
value it was trained on: asked for 2025 by a model trained through 2024, every tree
answers 2024. It is the one feature whose value provably does not transfer across a
temporal boundary, which makes dropping it the obvious move.

Measured, it is clearly wrong:

| | R² | Median error | Bias |
|---|---:|---:|---:|
| With `sale_year` (shipped) | **0.731** | **18%** | −3.6% |
| Without | 0.109 | 38% | −35.1% |

Removing it costs 0.62 of R² and triples the bias. The feature's inability to
extrapolate is real and is what the horizon table measures; its *other* job — telling
the model that a 1996 price and a 2024 price are different quantities across thirty
years of training data — is worth far more. A model without it is asked to reconcile
both as one number, which is the failure the README records from the first UK
evaluation, when the model lost to a one-line baseline.

The lesson generalises past this feature: "this feature cannot extrapolate" is an
argument for retraining and for reading the bias, not for deleting the feature.

---

## Prediction intervals

A point estimate with a 26% median error is false precision, so every prediction is
served with an 80% interval. Until now that interval came from two LightGBM models
fitted at the 10th and 90th percentiles, and quantile regression offers **no coverage
guarantee** — it estimates a conditional quantile and hopes the estimate transfers.
On this data it did not: the interval was under-covering, and the application said so
in a footnote rather than fixing it.

It is now **conformalised** (CQR — Romano, Patterson & Candès, 2019). The quantile
models are kept, because they carry the shape of the uncertainty — wide where the
market is thin, narrow on a street of identical terraces — and their width is
corrected by a constant learned from held-out data:

    score = max(lower(x) − y,  y − upper(x))
    q     = the ⌈(n+1)(1−α)⌉-th smallest score
    interval(x) = [lower(x) − q,  upper(x) + q]

If the calibration rows are exchangeable with the rows being predicted, this covers
the truth at least 1−α of the time. Finite-sample, and with no assumption about the
model.

### Exchangeability is spatial, and it is the whole result

Measured on 2,000,006 sales across the sixteen districts, five folds, seed 42 —
identical frame and folds in every row, so the only thing that changes is **where the
correction was learned from**:

| Method | Coverage | Median width | Guarantee |
|---|---:|---:|---|
| Quantile regression (what was served) | 0.741 | 2.57× | none |
| Quantile regression, smaller training set¹ | 0.721 | 2.50× | none |
| Conformal, calibrated in-sample | **0.721** | 2.50× | void |
| **Conformal, calibrated on held-out blocks** | **0.802** | **3.02×** | **≥ 0.80** |

¹ The conformal rows hold a quarter of each training fold back for calibration, so
their quantile models see 60% of the data rather than 80%. The controlled comparison
is therefore 0.721 → 0.802; against the interval the application actually served it
is 0.741 → 0.802.

**The third row is the finding.** Calibrated on a random sample of its own training
rows — which is what "we added conformal prediction" looks like when the spatial
structure is ignored — the correction came out at **−0.0001 to −0.0007** across the
five folds. Essentially zero, and slightly negative, so it made the interval
marginally *worse* (0.7214 → 0.7210) while carrying the vocabulary of a guarantee. The
reason is that a model's residuals on rows from neighbourhoods it trained on are
nothing like its residuals in a neighbourhood it has never seen, so a correction
learned from the former does not transfer. It is the same train/test mismatch
recorded above for the nearest-neighbour price feature, relocated into the
uncertainty estimate — and it would have looked fine under random k-fold.

Calibrating on whole H3-6 blocks held out of training, the correction is 0.055–0.150
across folds and coverage arrives at 0.802 against a nominal 0.80. The cost is width:
3.02× against 2.50×, about 21% wider. That is what the honest interval costs, and it
is the correct trade — an interval that claims 80% and delivers 72% is more dangerous
than a wide one.

These figures move by a thousandth or two between runs on identical data, folds and
seed: LightGBM's threaded histogram construction is not bit-reproducible, so the
per-fold corrections shift slightly and the headline coverage with them. Two
consecutive runs gave 0.8040 and 0.8021. The numbers in this section are the ones in
the committed `evaluation_report_GB.json`; a re-run reproducing 0.80 rather than
exactly 0.8021 is the method working, not a regression.

Three disjoint sets of blocks per fold make this work: the model trains on one, the
correction is learned on a second, and coverage is measured on a third. See
[`ml/evaluation/conformal.py`](../../src/backend/app/infrastructure/ml/evaluation/conformal.py)
and `conformal_intervals` in
[`harness.py`](../../src/backend/app/infrastructure/ml/evaluation/harness.py).

### Per build form, because one average hides a lot

80% marginal coverage is consistent with 95% on one kind of home and 55% on another, so
a correction is also computed **per build form** (Mondrian conformal), which makes the
guarantee hold within each group rather than only on average across them. The group
has to be readable from the features and never from the price, which build form is —
and it is the field the loader used to discard.

| Build form | Sales | Uncalibrated | Calibrated | Correction | Width |
|---|---:|---:|---:|---:|---:|
| Detached | 358,319 | 0.775 | **0.794** | 0.030 | 3.00× |
| Semi-detached | 609,347 | 0.749 | **0.805** | 0.053 | 2.67× |
| Terraced | 711,696 | 0.673 | **0.795** | 0.145 | 3.19× |
| Flat | 320,393 | 0.718 | **0.820** | 0.103 | 3.42× |
| Unknown | 251 | 0.697 | 0.761 | 0.236 | 4.94× |

The uncalibrated intervals spread across ten points of coverage — terraced homes at
0.673 against detached at 0.775 — and calibration brings every form within roughly a
point of nominal. **Terraced houses needed 4.8× the correction detached ones did**
(0.145 against 0.030): the most numerous and most tightly clustered build form is also
the one whose quantile intervals transferred worst to an unseen block, which is what
spatial autocorrelation predicts and what random k-fold would have hidden.

A group too small to calibrate on its own falls back to the pooled correction and is
named in the report under `pooled_groups`, rather than being handed a correction from
a handful of rows and an implied guarantee.

`unknown` — 251 sales the Price Paid backfill could not match — sits on both sides of
that floor, and the row above should be read with care. Within a fold it has roughly
60 calibration rows, below the 200-row floor, so the **0.761 it measures is the pooled
correction's result**. Across all 2,000,006 rows it has 251, clears the floor, and is
served a correction of its own (0.236). So for this one group — 0.013% of sales — what
is served is not quite what was measured. It is documented rather than engineered
around: the alternative is a share floor on top of the row floor, which is more
machinery than 251 properties justify.

### What the API serves

The served correction is **0.0900** pooled, with the per-build-form values above,
measured over all 2,000,006 out-of-fold rows. Each row's raw bounds come from a model
that never saw its neighbourhood, so the pooled scores answer the same question each
fold's correction does — how wrong is this interval in an unseen neighbourhood — over
the whole dataset rather than a fifth of it.

Two honest qualifications:

1. The served model is trained on every row, so it has no held-out rows of its own to
   calibrate on; the correction comes from the folded measurement. For a model fitted
   on more data than the folds saw, that correction is mildly **conservative**, which
   is the safe direction for an interval.
2. The quoted coverage is the held-out per-fold figure (0.802), not the pooled
   correction's coverage on its own calibration rows (0.800) — one scalar fitted and
   measured on the same rows is mildly optimistic, even at two million of them.

The response reports `method`, `calibrated`, `measured_coverage` and `widened_by`, and
carries the uncalibrated bounds beside the served ones. A model trained before
calibration existed loads with `calibration = None` and serves the old interval with
`calibrated: false`, rather than claiming a guarantee it does not have.

### The published 64% does not reproduce

`evaluation_report_GB.json` has recorded `prediction_intervals.empirical = 0.6407`
since 2026-09-14. Re-measured today, the same configuration — same script, same seed,
same 2,000,006-row sample size, same sixteen districts, five folds — gives **0.7413**.
Both figures are now in the artifact, the new one under `prediction_intervals.remeasured`.

The probable cause is that the underlying rows moved: at an identical seed and sample
size the frame now spans **13,631 H3-8 cells against the 13,657** the report records,
so the population being sampled is not the one it was sampled from in September. That
is an inference from the cell count, not a measurement of the cause — the September
database state no longer exists to re-run. Treat the 0.6407 as stale rather than as a
contradiction, and the 0.741 → 0.802 comparison as the one measured on a single copy
of the data.

---

## Known failure modes

Measured out-of-fold under spatial blocking. Detail in
[`research/03_model_and_residuals.ipynb`](../../research/03_model_and_residuals.ipynb).

| Failure | Evidence |
|---|---|
| **Regression to the mean** — the dominant error | Over-predicts the cheapest decile by ~2×, under-predicts the most expensive by ~3× |
| **Farms and vacant land** | Median error ~90%; farms systematically under-valued (value depends on water rights and improvements the roll does not publish) |
| **Approximate geocoding** | The 336 properties placed at a parent parcel's centroid are measurably worse than the ~63% overall median error |
| **Weak cross-town transfer** | R² −0.143, still worse than predicting the mean, but close. Improved from −2.194 (two towns, raw coordinates) to −0.484 (two towns, amenities) to −0.143 (three towns), and fold SD fell from 1.06 to 0.12 — most of the earlier catastrophe was having only two towns |
| **Spatially clustered residuals** | Whole pockets biased in one direction — the signature of the autocorrelation that makes random k-fold dishonest |

---

## Limitations

1. **Three municipalities.** Better than two — adding the third moved cross-town R² from −0.484 to −0.143 and cut its fold SD from 0.37 to 0.12 — but three towns still cannot establish national generalisation, and all three are Western Cape.
2. **Amenity coverage is OpenStreetMap's.** Rural and township areas are
   systematically under-mapped in OSM, so a large "distance to nearest school"
   can mean no school nearby or simply no mapped school. This is not measured.
3. **One roll year per town.** No temporal holdout is possible, so nothing here
   measures how the model ages. This was a planned part of the analysis that the
   data could not support.
4. **Building size, but not building quality.** Footprints now give the model how much
   is built on a plot, which is what separated a cottage from a mansion. Nothing gives
   it age, condition, storeys or finish: two houses of the same footprint on the same
   street are still identical to it. The footprints are satellite detections of varying
   imagery date, not a survey, and Oudtshoorn has none. The model still compresses toward
   the middle of the market, less than before.
5. **Municipal values are not market prices.** A roll value is an administrative
   estimate for rating, produced on a mass-valuation basis. It correlates with
   market price but is not the same quantity.
6. **Valuation dates differ** between the two towns (2023 vs 2018/19), which
   confounds part of the cross-town comparison with five years of price movement.
7. **Interval coverage is marginal and group-conditional, not per-property.** The
   calibrated interval covers 80.4% of all sales, and 79.7–82.4% within each build
   form. Neither is a statement about one address: conformal prediction guarantees a
   rate over a population, and nothing here identifies *which* 20% of properties its
   interval misses. A buyer reading one estimate is asking the question the method
   does not answer.
8. **The correction is calibrated on sixteen districts and served nationally.** The
   evaluated frame is the sixteen districts listed in
   [`docs/datasets/`](../datasets/README.md); the served model is trained on a sample
   drawn from all 467. Nothing measures whether a district outside the sixteen needs a
   larger correction, and cross-district R² of 0.175 is a reason to expect it might.
9. **Nothing measures how the *interval* ages.** The point estimate now has a temporal
   evaluation (see *Holding out time*), and it shows a bias that grows with the
   forecast horizon — reaching −22% seven years out. The conformal correction is still
   calibrated on spatially held-out blocks *within* the same period, so no figure here
   says what coverage an 80% interval achieves a year after training. Given a bias that
   large at the horizon, it is unlikely to be 80%, and an interval centred on a drifting
   estimate will miss low. That measurement has not been done.
10. **The model has a shelf life, and nothing enforces it automatically.** Every
    response now reports how far past its training data it reaches and what that is
    measured to cost, and `make retrain` rebuilds the chain in one command — but
    nothing *runs* that command on a schedule, and on free infrastructure nothing can:
    the database is 19 GB on a single machine. A model left unretrained will keep
    answering, and keep saying that it is stale, which is a mitigation rather than a
    fix.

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

The fastest check needs no data of your own. It runs the same harness on a
committed 24,180-sale extract of real Price Paid data and takes about two minutes:

```bash
make db-start && make demo
```

It reproduces the *shape* of the table above — naive above honest, cross-district
near zero — on three districts rather than sixteen and without the amenity,
environment and building features, so its absolute scores are lower and are not
comparable to the published ones. See
[docs/datasets/demo-extract.md](../datasets/demo-extract.md).

For the full evaluation:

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
| Recommender fair value | `POST /api/v1/recommender/recommendations`, from `data/models/fair_value_{ZA,GB}.joblib` — rebuild with `PYTHONPATH=src/backend python scripts/train_fair_value_models.py` (about 10 minutes, mostly the UK) |

Three properties of the serving path are deliberate:

1. **Honest metrics travel with every prediction.** The response embeds the
   spatial-CV R² and the 63% median error, and the UI renders them as a warning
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
