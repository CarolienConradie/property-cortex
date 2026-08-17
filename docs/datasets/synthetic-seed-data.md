# Synthetic seed data

| | |
|---|---|
| **Produced by** | `scripts/seed.py` |
| **Source tag** | `municipal_valuation` |
| **Records** | 234 valuations across 347 properties |
| **Status** | **Local development and demo only. Excluded from all model training.** |

## What it is

Properties invented with `random.uniform`, `random.choice` and `random.choices` —
coordinates jittered around Cape Town suburb centres, bedrooms drawn from a weighted
distribution, values generated rather than observed.

It exists so the application has something to render locally without a full ingest.

## Why it must never train a model

A model fitted to a random generator learns the generator. Before the real rolls
were wired in, the valuation ensemble was trained on this data, and every metric it
reported was meaningless.

The distributions are not even approximately right:

| | Synthetic | Real (Oudtshoorn) | Real (Theewaterskloof) |
|---|---|---|---|
| Median value | R4,882,386 | R305,000 | R125,500 |
| Minimum | R1,066,300 | R1,000 | R500 |

The synthetic median is roughly **sixteen times** the real one — a world in which
the typical small-town Western Cape property is worth several million rand.

## The guard

`REAL_VALUATION_SOURCE_PREFIX = "valuation_roll_"` in
`ml/training/ensemble.py`. Training and evaluation both filter on
`source LIKE 'valuation_roll_%'`, and training raises a message naming `seed.py` if
no eligible rows are found. Covered by
`test_source_tag_matches_training_provenance_gate`.
