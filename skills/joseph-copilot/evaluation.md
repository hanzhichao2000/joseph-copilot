# Evaluate forecasts and strategies across three layers

Answer the user's question at the layer they asked about. Keep the layers
separate and never present one layer's numbers as another layer's result:

| Layer | Question it answers | Inputs | Entry |
|---|---|---|---|
| 1 Signal / Factor | Do scores rank or predict forward returns? | paired signals + labels, or factor samples | `--target paired`, `--demo`, `--target factor --mode ...` |
| 2 Ideal portfolio | What would frictionless weights earn? | weights + returns, or eligible + levels matrices | `--target portfolio` |
| 3 Funded account | What did a whole-lot account earn after fees and cash constraints? | standard Mini batch result directory | `--target mini` |

For a directory, specify the target; if it is unclear, ask the user instead of
inferring it from directory contents. `--labels` selects paired evaluation,
`--mode` selects factor evaluation, and `--returns` or `--levels` selects ideal
portfolio evaluation. For `--target portfolio`, a directory is resolved from
`weights.csv` + `returns.csv` or `eligible.csv` + `levels.csv`. Validate the
inputs for the chosen target; on failure, correct the input and retry the same
target, without switching evaluation tasks.

`--demo` only produces a synthetic layer 1 paired signal report. It does not
cover factor, ideal portfolio or funded-account evaluation, and must never
replace a requested real evaluation.

## Layer 1 — Signal / Factor

### Paired signals and labels (`--target paired`)

- **Paired CSV files** — `joseph-copilot evaluate predictions.csv --labels outcomes.csv --output ./signal-results`
- **One directory with signals.csv and labels.csv** — `joseph-copilot evaluate ./experiment --target paired --output ./signal-results`

`predictions.csv` (seven columns):

```csv
date,available_at,symbol,score,horizon,model_id,fold
```

`outcomes.csv`:

```csv
date,symbol,horizon,entry,exit,actual
```

Use ISO dates for date, entry and exit (`YYYY-MM-DD`, `date < entry < exit`).
Entry and exit are session dates, never prices. Use positive whole-session
horizons and decimal returns. Preserve model and fold identities. Require one
signal per model, symbol, date and horizon, and one independent label per
symbol, date and horizon. Never invent labels.

Labels may omit `symbol` and `horizon` when the signals contain a single
series; they are filled from the signals. Optional `return_definition` and
`label_version` columns may be supplied together as provenance. `available_at`
must be blank or a timezone-qualified ISO timestamp.

Non-finite `score` or `actual` values (`NaN`, `inf`, `-inf`) are dropped before
scoring and recorded as `non_finite_pair` rows in `exclusions.csv` (per affected
model and date); `n`, `mae`, `hit_rate` and monthly IC use only finite pairs.
Non-numeric text still fails validation. Duplicate keys, invalid dates, missing
timezones on `available_at`, `return_definition`/`label_version` supplied alone
or inconsistent within a series, and no common finite dates still reject the
input. Never pre-clean non-finite rows by hand; let the evaluator audit them.

High/low groups default to `equal_month` (midpoint rank halves averaged over
valid IC months); `joseph_copilot.generic.run(..., grouping="pooled")` is an
explicit Python diagnostic option and leaves `rank_ic`, `monthly_ic`, `icir`,
`hit_rate` and `mae` unchanged. ICIR is mean monthly IC divided by sample
standard deviation (`ddof=1`) when std > `1e-12`, else missing.

When `--labels` is omitted, the CLI uses a `labels.csv` next to the signals
file (or inside the directory). Before running it, confirm with the user that
this file belongs to the same series; never borrow a neighboring labels file
without that confirmation.

If labels are absent, the CLI prints input diagnostics only and exits non-zero:
report those diagnostics and ask for matching labels. Never substitute the demo
for a real evaluation.

### Factor diagnostics (`--target factor`)

Factor evaluation answers a layer 1 question only: how scores relate to
forward returns in the sample. It is not an account return, an ideal portfolio
or evidence of tradable alpha.

Input is one CSV with these columns:

```csv
timestamp,score,forward_return[,symbol][,direction]
```

- `timestamp`, `score`, `forward_return` are required in every mode.
- `cross_sectional` also requires `symbol`: each timestamp is one cross section.
- `time_series` uses one symbol per series and groups by Shanghai calendar month.
- `event_strength` also requires `direction` (`+1` or `-1`); |score| is ranked
  against direction-adjusted signed returns, also by Shanghai calendar month.
- `forward_return` is a decimal fraction. Non-finite `score`/`forward_return`
  pairs are dropped before scoring and counted in `run.json` as
  `non_finite_dropped`; non-numeric text, missing required columns, duplicate
  keys and mixed symbols in single-symbol series are rejected.
- Timestamps may be ISO dates or datetimes; timezone-qualified values are
  converted to Asia/Shanghai.

```sh
joseph-copilot evaluate factor.csv --target factor --mode cross_sectional --output ./factor-results
joseph-copilot evaluate factor.csv --target factor --mode time_series --output ./factor-results
joseph-copilot evaluate factor.csv --target factor --mode event_strength --output ./factor-results
```

Outputs: `report.html`, `summary.csv` (`events`, `valid_periods`, `rank_ic`,
`icir`, `spread_bps`, `directional_bps`), `periods.csv` (`period`, `events`,
`directional_bps`, `rank_ic`, `spread_bps`) and `run.json`. `rank_ic` is the
mean rank correlation across valid periods; `icir` is its mean divided by
sample standard deviation (`ddof=1`) when std > `1e-12`, else missing;
`spread_bps` is the mean high-minus-low midpoint rank spread; `directional_bps`
is the mean sign-adjusted return; bps means basis points (1 bp = 0.01%).
The same evaluator is available as
`joseph_copilot.factor.evaluate_factor(samples, mode=...)`, returning
`(summary, periods)`; the CLI is the standard entry and writes the report.

## Layer 2 — Ideal portfolio (`--target portfolio`)

This layer answers a frictionless simplification question: what would the
weights earn if fractional exposure were free, with no fees, no slippage, no
whole-lot rule and no cash constraint? It is not a funded account.

Two methods are supported; matrices are wide CSVs whose first column is `date`
and whose remaining columns are assets (rows are closing sessions, columns are
assets). Dates must be unique, strictly increasing and identical across the
pair; asset columns must be identical (order of columns may differ and is
aligned by name).

- **`weights` (default)** — `weights.csv` and `returns.csv`. Weights must be
  finite, non-negative and sum to at most 1 in every row; unallocated capital
  earns 0. Row t weights earn row t+1 close-to-close returns; returns of assets
  not held may be blank, but held assets need finite returns not below -1. The
  last row of weights earns nothing. Unit NAV starts at 1 on the first date.
- **`equal_weight`** — `eligible.csv` (date plus `true`/`false` per asset) and
  `levels.csv` (positive total-return levels). Every row with at least one
  eligible asset resets to equal weight at that close; holdings drift between
  rebalance rows. Missing or non-positive marks for eligible or held assets are
  rejected.

```sh
joseph-copilot evaluate ./portfolio --target portfolio --output ./portfolio-results
joseph-copilot evaluate weights.csv --returns returns.csv --target portfolio --output ./portfolio-results
joseph-copilot evaluate eligible.csv --levels levels.csv --target portfolio --method equal_weight --output ./portfolio-results
```

A directory is resolved from `weights.csv` + `returns.csv` (weights) or
`eligible.csv` + `levels.csv` (equal_weight); if both pairs exist, pass
`--method` explicitly. `--returns` implies weights and `--levels` implies
equal_weight for file inputs. Outputs: `report.html`, `metrics.csv`
(`mode=frictionless`; total, CAGR, volatility, Sharpe, Sortino, max drawdown,
max drawdown days, Calmar), `nav.csv`, `annual.csv` and `run.json`. Volatility,
Sharpe and Sortino use 252 sessions per year and a zero risk-free rate; CAGR
uses the calendar span. Python entry points:
`joseph_copilot.portfolio.evaluate_portfolio(weights, returns)` and
`joseph_copilot.portfolio.evaluate_equal_weight(eligible, levels)`.

## Layer 3 — Funded account (`--target mini`)

- **Standard Mini batch directory** (run.json and manifest.json) —
  `joseph-copilot evaluate ./batch --target mini --output ./strategy-results`.

This runs on the built-in `joseph-mini` core dependency installed with Copilot
and answers the whole-lot, fees and cash-constrained account question. `doctor`
reports the core `joseph-mini` version without importing optional packages.
Mini evaluation reads the single account from `configuration.accounts`, or from
`configuration.portfolio.accounts` in historical results. Its configured
initial capital must match the sum of the instance ledger initial balances;
daily equity, fills and booked commissions must also reconcile. Mini v1 results
without run configuration, results with multiple accounts, and configurations
containing both account representations are rejected. Outputs are
`report.html` and `run.json`; fills and costs come from simulation. Report the
interval, portfolio return, drawdown and booked fees, and never present the
funded account as if it were the frictionless ideal portfolio or a factor
diagnostic.

## Failure, retry and non-substitution

Treat validation failure as a stop for scoring. If the CLI rejects either input,
quote the error, identify the affected keys or rows and explain the correction
the producer must make. Do not change or deduplicate inputs, infer dates from
prices, patch the evaluator or produce scores after a rejection.

Never recompute metrics with hand-written code, and never answer an evaluation
request by computing your own indicators when a CLI target can produce them.
All three layers are reachable through the CLI targets above; if a layer still
cannot answer, report the missing capability or input and point to the
corresponding target (or documented Python API) instead of substituting your
own calculation. Do not silently change the target or substitute the synthetic
demo for a real evaluation.

## Explain the result

Read the receipt, report and saved tables the successful run actually writes,
using the installed version's documented output layout. Link the local HTML and
use the saved tables for follow-up comparisons; the HTML is an export of those
tables. For a research-report task, also deliver an executed notebook that
calls the same evaluation code and retains its outputs, because an HTML-only
report is not a finished research report. Lead with the actual interval, sample
size, identities and whether the run is synthetic.

- **Paired**: present a table per model × symbol × horizon with the metrics and
  coverage the run actually provides — currently Rank IC, MAE, directional hit
  rate, factor return, group returns, valid months, coverage and exclusions. If
  an expected metric or table is absent or renamed, mark it unavailable and
  never infer it. Rank IC is the rank correlation between predictions and
  outcomes, averaged over valid months; MAE is the average absolute prediction
  error; directional hit rate is the fraction with the correct sign; group
  returns are average outcomes by prediction rank; factor return is the equally
  weighted monthly high-minus-low spread. Report undefined metrics as
  unavailable.
- **Factor**: report mode, events, valid periods, Rank IC, ICIR, directional
  and spread bps, and `non_finite_dropped`; state that these are descriptive
  sample diagnostics, not trading returns.
- **Ideal portfolio**: report method, interval, assets, total return, drawdown
  and the frictionless assumptions; state that costs, lots and cash constraints
  are excluded.
- **Funded account**: report interval, portfolio return, drawdown and booked
  fees; note that fills and costs come from simulation.

Always include a risk paragraph: disclose synthetic data when applicable,
overlapping labels, provenance and sample limitations, and what is not proven.
Never describe a diagnostic as live performance, and never infer trading
performance from factor returns.
