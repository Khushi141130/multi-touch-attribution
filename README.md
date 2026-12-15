# Multi-Touch Attribution for an Online Store

Which ad channels actually drive sales, and how should a $20,000 budget be split between them?

This project follows 500,000 simulated shoppers across five ad channels (Influencers, Google Shopping,
Retargeting Ads, Email and TikTok Ads). It gives each channel credit for the purchases with five
attribution models, then proposes a better budget split. It runs locally in about 15 seconds and
includes a Databricks notebook that writes every step to Delta tables.

It is adapted from the Databricks [multi-touch attribution solution accelerator](https://github.com/databricks-industry-solutions/multi-touch-attribution),
rebuilt as a tested Python package with two extra models and an exact Markov chain solver.

## Results (seed 42)

29,859 of 500,000 shoppers bought (6.0%), across 2,750,393 ad touches in Nov–Dec 2026.

![Attribution by model](outputs/charts/1_attribution_by_model.png)

| Channel | Budget share | Markov credit | Cost per purchase | Proposed change |
| --- | --- | --- | --- | --- |
| Email | 10% | 17% | $0.39 | +$1,410 |
| Google Shopping | 20% | 23% | $0.58 | +$588 |
| Retargeting Ads | 20% | 20% | $0.66 | +$56 |
| TikTok Ads | 20% | 17% | $0.77 | −$504 |
| Influencers | 30% | 22% | $0.90 | −$1,550 |

**Recommendation:** keep the $20,000 total, move about $2,000 from Influencers and TikTok Ads into Email
and Google Shopping. Influencers hold 30% of the budget but earn 22% of the credit; Email holds 10% and
earns 17%.

**Why five models?** Each rule tells a different story. Last touch gives Google Shopping 35% because it
usually comes right before checkout; first touch gives Influencers 28% because shoppers discover the
store through them. The Markov chain credits every step of the journey, so it sits between the two.

Full tables: [`outputs/summary.md`](outputs/summary.md). Written report: [`docs/REPORT.md`](docs/REPORT.md).

## Quick start

From this folder, one command sets everything up and opens the results dashboard in your browser:

```bash
./start.sh
```

Or double-click `start.command` in Finder. The dashboard runs at <http://127.0.0.1:8765> and lets you re-run
the analysis with a different budget, number of shoppers or random seed. Stop it with Ctrl+C.

`start.sh` builds the Python environment in `.venv` the first time, and rebuilds it if it is missing,
broken, or was created before the folder was moved or renamed. It needs Python 3.10 or later
(`brew install python@3.12`); on macOS the built-in `python3` is 3.9, which is too old, so the script
looks for a newer one first.

| Command | What it does |
| --- | --- |
| `./start.sh --refresh` | re-run the analysis before starting the dashboard |
| `./start.sh --port 9000` | use another port (busy ports are skipped automatically) |
| `.venv/bin/python run.py` | run the analysis only, no dashboard |
| `.venv/bin/python -m pytest` | run the tests |
| `.venv/bin/ruff check . && .venv/bin/ruff format --check .` | check code style (the same check the CI pipeline runs) |

Results go to `outputs/`: `summary.md`, five charts in `outputs/charts/`, six CSV tables in `outputs/tables/`.

Options for `run.py`:

| Option | What it does |
| --- | --- |
| `--users 50000` | fewer shoppers, faster run |
| `--seed 7` | different random data (same seed = same numbers) |
| `--budget 30000` | test another total budget |
| `--config config/my_store.yaml` | run your own scenario |
| `--save-raw` | also save every touch to `outputs/data/touches.csv` (~200 MB) |

## Project structure

```
Multi-touch attribution for an online store/
├── .github/workflows/ci.yml    CI/CD pipeline: lint, tests on Python 3.10–3.12, analysis run, dashboard check
├── start.sh                    one command: set up the environment and start the dashboard
├── start.command               double-click version of start.sh (macOS Finder)
├── serve.py                    local web dashboard (Python standard library, no extra packages)
├── run.py                      command-line entry point for the analysis
├── config/ecommerce.yaml       channels, rates, dates and budget (edit this to change the story)
├── src/mta/
│   ├── config.py               load and validate the scenario
│   ├── data_generator.py       simulate shopper journeys (vectorised with NumPy)
│   ├── journeys.py             one path per shopper: Start > Influencers > Email > Conversion
│   ├── heuristics.py           first touch, last touch, linear, time decay
│   ├── markov.py               transition matrix, exact absorbing-chain solve, removal effect
│   ├── budget.py               cost per purchase and the proposed budget
│   ├── charts.py               report charts (matplotlib)
│   ├── dashboard.py            builds the dashboard page from the outputs
│   └── pipeline.py             runs every step and writes the outputs
├── tests/                      17 pytest tests, including the accelerator's worked Markov example and the server
├── databricks/
│   └── multi_touch_attribution_ecommerce.py   Databricks notebook: same pipeline on Delta tables
├── docs/REPORT.md              written project report
└── outputs/                    generated charts, tables and summary
```

## How it works

1. **Generate** shopper touches. Each shopper sees 1–10 ads about 2 days apart. 6% of shoppers buy; their
   last ad is drawn from each channel's `closer` weight, every other ad from its `middle` weight.
2. **Build journeys**: sort each shopper's touches into a path such as
   `Start > Influencers > Google Shopping > Conversion` (or `> Null` with no purchase).
3. **Rule-based credit**
   - *First touch*: all credit to the first ad.
   - *Last touch*: all credit to the last ad before buying.
   - *Linear*: equal credit to every ad in the journey.
   - *Time decay*: an ad 7 days before the purchase gets half the weight of the final ad.
4. **Markov chain credit**: turn all paths into transition probabilities between states, solve the
   absorbing chain for P(purchase), then remove each channel in turn. The drop in P(purchase) is the
   channel's *removal effect*; credit = removal effect ÷ sum of removal effects.
5. **Budget plan**: proposed spend = Markov credit share × total budget. A credit-to-budget ratio above 1
   means the channel is underfunded.

**Improvement over the original accelerator:** the original walks the graph recursively and stops when a
journey revisits a channel, which drops many journeys and gives P(purchase) ≈ 1.6% against a real 6%.
This project solves the chain exactly as a linear system, so the model's P(purchase) matches the
observed rate (5.97% vs 5.97%) and credit is not skewed toward channels that appear once.

## Changing the scenario

Edit [`config/ecommerce.yaml`](config/ecommerce.yaml) or copy it to a new file:

```yaml
channels:
  - name: Google Shopping
    closer: 0.35        # how likely this channel is the last ad before a purchase
    middle: 20          # how often it appears earlier in a journey
    budget_share: 0.20  # share of today's budget (all channels must add up to 1.0)
```

Channel names can be anything except `Start`, `Conversion` and `Null`. The config is checked on load and
gives a clear error if, for example, the budget shares don't add up to 1.0.

## CI/CD pipeline (GitHub Actions)

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push and pull request:

| Job | What it checks |
| --- | --- |
| **Lint** | `ruff check` and `ruff format --check`, plus a syntax check of every Python file including the Databricks notebook |
| **Tests** | the 17 pytest tests on Python 3.10, 3.11 and 3.12 |
| **Analysis** | a 100,000-shopper run; checks that the proposed budget adds up, every model's credit sums to 100%, and the Markov chain matches the observed purchase rate; smoke-tests the dashboard server |

The analysis job writes the results summary to the run page and uploads the charts, tables and summary
as a downloadable **attribution-results** artifact (kept 30 days). From the **Actions** tab you can also
start a run by hand with a different number of shoppers or budget (**Run workflow**).

To turn it on, put the project on GitHub:

```bash
git init -b main
git add .
git commit -m "Multi-touch attribution project"
git remote add origin https://github.com/<your-username>/<repo-name>.git
git push -u origin main
```

## Running on Databricks

1. Add this folder to a Databricks Git folder (Repos).
2. Open `databricks/multi_touch_attribution_ecommerce.py` and attach a cluster (DBR 13.3 LTS or later).
3. Set the widgets (catalog, schema, shoppers, seed, budget) and Run all.

The notebook writes `bronze_touches`, `gold_user_journey` (built in Spark SQL), `gold_attribution`,
`gold_transition_matrix`, `gold_cost_per_conversion` and `gold_budget_plan` as Delta tables, ready for a
Databricks SQL dashboard. It reuses the same `src/mta` code as the local run. It has not yet been run on a
Databricks workspace; the local pipeline and tests have.

## Limitations

- The data is simulated: results follow from the settings in the config. Real touch data
  (`uid, time, channel, conversion`) can replace the generator without changing later steps.
- Credit counts purchases, not revenue; a channel bringing fewer but bigger orders is undervalued.
- The budget rule is linear. Real returns fall as spend grows, so large shifts should be tested in steps.
