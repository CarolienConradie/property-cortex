# Facts to update in the two portfolio repositories

Written after the conformal-interval, temporal-validation and demo pushes. Every
figure below is from the committed `data/models/evaluation_report_GB.json`, the
model card, or a counted run — none is estimated.

Both entries predate the England-and-Wales narrowing and still describe a
two-country project, which is the largest correction on this page.

---

## 1. `developer-portfolio/src/data/projects.ts` — slug `property-cortex`

### Wrong, fix these

| Field | Says | Should say |
|---|---|---|
| `stack` → Frontend | `React 18` | **React 19** (`frontend/package.json` is `^19.2.0`; the README badge already says 19) |
| `gallery[0].caption` | "the same model scored **four ways**" | "scored **five ways**" — a temporal split was added |
| `caseStudy` → "What's next" | "The median error is 26% … Next is closing that gap with more free data." | The interval is now calibrated, so the honest next step is different. Suggest: *"The median error is 26%, so the app says plainly it may not value a single house. Its 80% interval now measures 80% coverage rather than 74%. Next is retraining on a schedule — held out by year, a seven-year-old model runs 22% low."* |

### Missing, add these

- **`impact`** — add a third or replacement line:
  *"Reproduce the headline numbers in 90 seconds: `make demo` runs the same evaluation over a committed 24,180-sale extract of real Land Registry data."*
  This is the single most reviewer-facing change and nothing in the entry mentions it.
- **`impact`** — the intervals:
  *"Prediction intervals carry a coverage guarantee: 80.2% measured against a nominal 80%, up from 74%."*
- **`tech`** — add `Conformal prediction`.
- **`stack`** → Data & ML — add `Conformal prediction (CQR + Mondrian)`.
- **`stack`** → Testing — currently `pytest`, `Codecov`; add `vitest`.

### Still correct, leave alone

`tagline`, `status: 'In progress'`, `summary`, `why`, `hard`, `learned`,
`accent`, `SQLAlchemy 2.1` (pyproject pins `>=2.1.0b1`), the architecture
diagram, and `impact[1]`'s 0.679-against-0.836 contrast.

---

## 2. `project-directory/src/data/catalog/property-cortex.ts`

### Wrong, fix these

| Field | Says | Should say |
|---|---|---|
| `description` | Opens "96,395 municipal valuations from four Western Cape municipalities **and** 29.6M HM Land Registry sales … train **per-country** LightGBM valuation models" | The South African half was removed in September 2026. It is one country, one model. The ZA data and migrations remain in the database and the evaluation is kept in the model card, but no code serves it. |
| `description` | "the RAG assistant is API-only since the 2026-08-20 cleanup" | Still true, but the date is now one of several; consider dropping the date |
| `backend` → LightGBM `note` | "per country and property class" | No longer per country |
| `testing[0]` | "250 tests across 25 files (249 pass, 1 skips …), plus **14 vitest tests across 2** frontend files" | **329 tests across 31 files** (328 pass, 1 skips — the opt-in real-database guard), **322 in CI**, plus **57 vitest tests across 10** frontend files |
| `dataSources[0]` | Western Cape rolls listed as a current source | Reword as historical: the data is in the database, the ingest code is gone |
| `deploy[0].url` | `app.propertycortex.co.za (aspirational DNS)` | A `.co.za` domain for an England-and-Wales project, and the DNS does not exist. Either drop the row or mark it clearly as never-registered |
| `highlights[0]` | "spatial-block CV (R² 0.679) against the inflated random split (0.836)" | Correct, but now understates: it is **five** splits, and the temporal one is the interesting addition |

### Missing, add these

- **`highlights`** — replace the three existing entries with, or add:
  - *"Five-way evaluation: 0.839 leaked, 0.679 holding out neighbourhoods, 0.175 in an unseen district, 0.731 in a year that had not happened yet"*
  - *"Conformal prediction intervals calibrated on held-out H3 blocks — 80.2% measured coverage against a nominal 80%, replacing quantile intervals that delivered 74%"*
  - *"`make demo` reproduces the evaluation on a committed 24,180-sale real extract in 90 seconds, with no downloads"*
- **`backend`** — add `{ name: "Conformal prediction", note: "CQR with a Mondrian correction per build form; calibration blocks held out of training" }`.
- **`dataSources`** — add the committed demo extract (24,180 sales, OGL v3.0, `docs/datasets/demo-extract.md`).
- **`showcase.todo`** — the existing entry ("Pick a free host that can serve PostGIS, or ship a pre-computed read-only slice") is still open and still right. `make demo` is reproducibility, not hosting; do not tick it.
- **`linting`** — unchanged, but note ESLint now has a config that runs.

### Still correct, leave alone

`tagline` (already England and Wales), `slug`, `name`, `category`, `status`,
`showcase.tier`/`repo`/`repoPlan`/`reason`, `repoUrl`, `platformTypes`,
`languages`, `auth`, `stateManagement`, `styling`, `buildTools`,
`packageManager`, `formsValidation`, `typeChecking`, the whole `ci` block,
`setup`, `versionControl`, `license`, and the Price Paid / OSM / ONSPD /
Open-Meteo data sources.

---

## 3. Numbers both entries can quote

| Claim | Figure | Source |
|---|---|---|
| Recorded sales | 29,604,634 at 15,701,348 addresses | `properties`, `property_valuations` |
| Evaluated on | 2,000,006 sampled from 16 districts | `evaluation_report_GB.json` → `dataset` |
| Leaky random k-fold | R² 0.839 | `cross_validation` |
| Honest spatial-block | **R² 0.679**, 26% median error | `cross_validation` |
| Cross-district | R² 0.175 | `cross_validation` |
| Temporal | R² 0.731, 18% median error | `temporal_evaluation` |
| Interval coverage, before | 74% at a nominal 80% | `prediction_intervals.remeasured` |
| Interval coverage, after | **80.2%**, width 3.02× | `conformal_intervals.calibrated_spatially` |
| Bias at seven years | −21.7% | `temporal_evaluation.by_horizon` |
| Build form / tenure / new build worth | 0.092–0.096 spatial-block R² | model card, three seeds |
| Demo | 24,180 real sales, ~90 s, 0.178 R² gap | `make demo` |
| Tests | 329 backend / 31 files, 57 frontend / 10 files | counted |

## 4. Do not claim

- **No hosted demo exists.** `make demo` is a local reproduction. Neither entry
  should imply a public link.
- **The demo's scores are not the published scores** — three districts, no
  amenity features. Quote 0.679, never the demo's 0.510.
- **The temporal split is not "the hardest test".** It scores better than spatial
  blocking because it holds out *when* and keeps *where*.
- **No accuracy figure for the rental, appreciation, investment, clustering or
  similar-property models.** They remain unvalidated and both entries should keep
  saying so.
