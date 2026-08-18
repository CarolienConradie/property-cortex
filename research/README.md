# Research notebooks

Read in order. Each is paired: the `.py` file (jupytext percent format) is the
source of truth and diffs cleanly; the `.ipynb` carries the executed outputs and
figures.

| Notebook | Question |
|---|---|
| [01 — Data provenance](01_data_provenance.ipynb) | Is the target variable real, and what is wrong with it? |
| [02 — Leakage and evaluation](02_leakage_and_evaluation.ipynb) | **How much of the model's apparent accuracy is an illusion?** |
| [03 — Model and residuals](03_model_and_residuals.ipynb) | Which properties does it get wrong, and in which direction? |

Notebook 02 is the centrepiece. Same model, same features, same 76,520 real
valuations across three municipalities — the only thing that changes is how the
data is divided:

| Evaluation | R² |
|---|---|
| Leaky features + random k-fold | 0.822 |
| Correct features + random k-fold | 0.801 |
| **Correct features + spatial blocks** | **0.484** |
| Correct features + cross-town | −0.143 |

## Running them

Requires a database populated by the valuation-roll pipelines.

```bash
pip install -e ".[dev,notebooks]"
```

```bash
PYTHONPATH=src/backend jupytext --to notebook research/*.py
```

Conclusions and formal limitations: [`docs/ml/model-card.md`](../docs/ml/model-card.md).
