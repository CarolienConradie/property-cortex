# Datasets

One page per source: where it comes from, what it licenses, how often it changes,
and what is wrong with it.

| Dataset | Status | Records | Page |
|---|---|---|---|
| Mossel Bay valuation roll | Live | 41,572 | [mosselbay-valuation-roll.md](mosselbay-valuation-roll.md) |
| Oudtshoorn valuation roll | Live | 17,843 | [oudtshoorn-valuation-roll.md](oudtshoorn-valuation-roll.md) |
| Theewaterskloof valuation roll | Live | 17,105 | [theewaterskloof-valuation-roll.md](theewaterskloof-valuation-roll.md) |
| Cape Town / George valuation rolls | **Unavailable** | — | [unavailable-sources.md](unavailable-sources.md) |
| Synthetic seed data | **Purged from this database** | 0 | [synthetic-seed-data.md](synthetic-seed-data.md) |

**76,520 properties, 76,520 valuations, all from published municipal rolls.** No
synthetic row survives; `scripts/purge_synthetic_data.py` asserts as much.

## Provenance rule

Every valuation carries a `source` string. Only rows whose source begins
`valuation_roll_` are eligible for model training; the filter lives in
`ml/training/ensemble.py` and `ml/evaluation/harness.py`. Synthetic rows cannot be
trained on by accident.

## Personal data

Municipal valuation services commonly publish owner names, and some publish account
arrears and metered consumption. **None of it is requested.** The ingest pipeline
uses an explicit field allowlist per municipality, backed by a denylist assertion
(`DENIED_FIELD_TOKENS`) that raises if a future edit introduces a matching column.
The guard is covered by tests that walk every configured allowlist.
