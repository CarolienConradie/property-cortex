# The 60-second demo

For showing this project to someone who has not seen it — an interviewer, a
reviewer, anyone with a minute. One idea, three beats, no feature tour.

**The idea:** *most model accuracy numbers are inflated by how the data was split,
and this project measures exactly how much.*

Do not open the dashboard first. The dashboard is the least interesting thing here.

---

## Before they arrive (2 minutes, once)

```bash
make db-start
make run-dev                      # terminal 1
cd frontend && npm run dev        # terminal 2
```

Open `http://localhost:5173/model-evaluation` and leave it on screen. Have a
terminal ready in the repo root.

---

## 0:00 — 0:20 · The table

Point at the five rows on the evaluation page.

> "This is one model. Same features, same rows, same hyperparameters. The only
> thing that changes between these rows is **how the data is divided**.
>
> Random k-fold says R² 0.84. Hold out whole neighbourhoods and it says 0.68.
> Hold out a district it has never seen, 0.18.
>
> Houses on the same street are near-duplicates. A random split puts one in
> training and its neighbour in the test set, so the model gets scored on rows it
> has effectively already seen. That 0.84 is the number most portfolio projects
> publish. **0.68 is the real one**, and the app says 26% median error next to
> every prediction it makes."

If they ask only one question it will be *"how do I know that's true?"* — which is
the next beat.

## 0:20 — 0:35 · Run it in front of them

```bash
make demo
```

> "That's a real extract of HM Land Registry data committed in the repo — 24,180
> genuine sales, three districts. No download. It builds its own database and runs
> the same harness those published numbers come from."

It takes about 90 seconds, so keep talking while it runs. When it lands:

> "Different numbers, because it's three districts instead of sixteen and it has
> none of the amenity features — the script says so itself. But **the gap
> reproduces**: 0.18 of R² still evaporates when you hold out neighbourhoods."

## 0:35 — 0:50 · The part most people skip

Back to the browser, scroll to **Prediction intervals**.

> "The model used to ship an 80% confidence interval that actually contained the
> right answer 74% of the time. So it's conformalised now — it carries a coverage
> guarantee, and it measures 80.2%.
>
> The interesting row is the middle one. If you add conformal prediction the
> obvious way, calibrating on the model's own training rows, the correction comes
> out at basically zero and buys you nothing — while still letting you say the
> word 'guarantee'. The calibration rows have to come from neighbourhoods the
> model never saw. **Where they come from is the whole result.**"

## 0:50 — 1:00 · The honest close

Scroll to **What happens as the model ages**.

> "And it holds out time, not just place. R² barely moves — but the model drifts
> low exactly as fast as the market rises. Frozen for seven years it's 22% under.
>
> So: it has a shelf life, nothing retrains it yet, and that's written in the model
> card rather than left for someone to find."

Stop there.

---

## If they have longer

Pick **one**, matched to who they are.

| They are | Open | Why |
|---|---|---|
| An ML engineer | [`conformal.py`](../src/backend/app/infrastructure/ml/evaluation/conformal.py) | The order-statistic detail, and the docstring explaining why exchangeability is spatial here |
| A data engineer | [`load_price_paid_bulk.py`](../scripts/load_price_paid_bulk.py) | Why the ORM pipeline could not load 29.6m rows, and what replaced it |
| A backend engineer | [`valuation_model.py`](../src/backend/app/infrastructure/ml/serving/valuation_model.py) | A model refusing to price another country's property, and why that was a 503 |
| A sceptic | [`model-card.md`](ml/model-card.md) | The nearest-neighbour feature that was built, measured, and *not shipped* |
| A product person | `/recommend` | Weights in the user's hands, every result explaining its own rank |

---

## Questions that come up

**"Why is 26% error acceptable?"**
It isn't, for valuing a house, and the app says so in those words. It is fine for
comparing neighbourhoods, which is what the recommender does.

**"Why not just use more data?"**
It has all of England and Wales — 29.6 million sales. The honest score is set by
how the data is split, not by how much of it there is. That's the finding.

**"Is the temporal split your hardest test?"**
No, and that surprised me. It scores *better* than spatial blocking, because it
holds out *when* and keeps *where* — the model still knows those neighbourhoods.
The five rows are five questions, not a ranking.

**"What's the weakest part?"**
Cross-district: R² 0.175. A model trained on these sixteen districts barely beats
guessing the mean in a seventeenth. It's in the table at full size.

---

## Do not

- Open the dashboard first, or walk the navigation.
- Say "AI-powered". Nothing here needs the phrase.
- Quote the 0.84. It is the number this project exists to argue against.
- Promise the hosted demo. There isn't one — `make demo` is what exists.
