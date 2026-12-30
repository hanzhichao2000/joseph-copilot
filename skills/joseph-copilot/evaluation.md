# Evaluate forecasts and strategies across three layers

Answer the user's question at the layer they asked about. Keep the layers
separate and never present one layer's numbers as another layer's result:

| Layer | Question it answers | Entry |
|---|---|---|
| 1 Signal / Factor | Do scores rank or predict forward returns? | CLI `--target paired`, `--demo`, `--target factor --mode ...` |
| 2 Ideal portfolio | What would frictionless weights earn? | Python API `joseph_copilot.strategy.evaluate_portfolio` / `evaluate_equal_weight` |
| 3 Funded account | What did a whole-lot account earn after fees and cash constraints? | CLI `--target mini` |

For a directory, specify `--target paired` or `--target mini`; `--labels` selects
paired evaluation and `--mode` selects factor evaluation. If the target is
unclear, ask the user instead of inferring it from directory contents. Validate
the inputs for that target; on failure, correct the input and retry the same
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

Empty fields and literal `NaN` are treated as missing in the two numeric
columns below. Invalid text reports the filename, physical starting line
(header on line 1) and column. A non-finite score leaves the other models on that
date `unpaired`. Without common finite dates, evaluation fails.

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

With predictions alone, diagnose the seven columns, keys, timestamps and
horizons locally without calling the evaluator. Report missing outcomes and
ask for the authorized source, series, window and return definition. Resume
the same evaluation with explicit `--labels` after confirming alignment.

When `--labels` is omitted, the CLI uses a `labels.csv` next to the signals
file (or inside the directory). Before running it, confirm with the user that
this file belongs to the same series; never borrow a neighboring labels file
without that confirmation.

### Factor diagnostics (`--target factor`)

Factor evaluation answers a layer 1 question only: how scores relate to
forward returns in the sample. It is not an account return, an ideal portfolio
or evidence of tradable alpha.

Input is one CSV with columns `timestamp,score,forward_return`; add `symbol`
for `cross_sectional` and `direction` (`+1` or `-1`) for `event_strength`.
`cross_sectional` treats each timestamp as one cross section (unique
timestamp + symbol keys); `time_series` and `event_strength` use one
observation per unique timestamp and group by Shanghai calendar month.
Use UTF-8, unique headers and exactly one field per column in each row.
Symbol identifiers are literal text (including leading zeroes) with no surrounding
spaces. Use numeric directions, never boolean values. The receipt hashes the
same bytes used for scoring. Empty or non-finite score/return pairs are dropped before scoring and counted in `run.json` as
`non_finite_dropped`. The installed Mini factor core
(`joseph_mini.experimental.factor_evaluation.evaluate_factor`) validates
columns, duplicates, symbols, directions and numeric values; do not pre-clean
rows by hand. On failure, quote the error and retry the same target.

```sh
joseph-copilot evaluate factor.csv --target factor --mode cross_sectional --output ./factor-results
joseph-copilot evaluate factor.csv --target factor --mode time_series --output ./factor-results
joseph-copilot evaluate factor.csv --target factor --mode event_strength --output ./factor-results
```

Outputs: `summary.csv` (`events`, `valid_periods`, `rank_ic`, `icir`,
`spread_bps`, `directional_bps`), `periods.csv` (`period`, `events`,
`directional_bps`, `rank_ic`, `spread_bps`) and `run.json`. The CLI writes
tables and a receipt only; reusable factor display belongs to Mini experimental
and is not reimplemented here. `rank_ic` is the
mean rank correlation across valid periods; `icir` is its mean divided by
sample standard deviation (`ddof=1`) when std > `1e-12`, else missing;
`spread_bps` is the mean high-minus-low midpoint rank spread; `directional_bps`
is the mean sign-adjusted return; bps means basis points (1 bp = 0.01%).
The same evaluator is `joseph_copilot.factor.evaluate_factor(samples, mode=...)`
returning `(summary, periods)`.

## Layer 2 — Ideal portfolio (Python API only)

The CLI intentionally has no layer 2 command. Use the two thin Python entry
points in `joseph_copilot.strategy`; they delegate to the installed Mini
analytics core and reuse the same NAV evaluator as layer 3:

```python
import pandas as pd
from joseph_copilot.strategy import evaluate_equal_weight, evaluate_portfolio

# Wide matrices: DatetimeIndex in the index, one column per asset,
# identical index and unique asset labels on both sides. Column order may differ.
result = evaluate_portfolio(weights, returns)     # closing weights + next-close returns
result = evaluate_equal_weight(eligible, levels)  # boolean membership + total-return levels
```

`evaluate_portfolio` delegates to
`joseph_mini.experimental.analytics.evaluate_portfolio`: row t weights earn row
t+1 close-to-close returns; weights must be finite, non-negative and sum to at
most 1 per row; unallocated cash earns 0 and unheld returns may be missing.
`evaluate_equal_weight` delegates to
`joseph_mini.experimental.analytics.evaluate_equal_weight`: rows are closing
sessions, every row with an eligible asset resets to equal weight, holdings
drift between reviews, and missing or non-positive marks are rejected.

Both are frictionless: fractional shares are allowed and no fees, lots or cash
constraints apply. Both return `StrategyEvaluation` (`metrics`, `annual` and
`curves` DataFrames with `mode="frictionless"`). This is not a funded account:
use `--target mini` for whole-lot fills, fees and cash constraints. If `doctor`
reports `ideal_portfolio` available, call these APIs instead of writing your
own NAV compounding; if the user needs a CLI report, say that layer 2 is
Python-only and offer the API path.

## Layer 3 — Funded account (`--target mini`)

### Account evidence

With only an HTML report or screenshot, explain visible metrics, period,
units and warnings. Mark missing details unknown. Do not claim to have
recomputed results or explain the cause of a gap from summary figures.
For re-evaluation obtain the complete original single-account batch including
both metadata files below and their referenced tables. A report export with
its own receipt is insufficient.

For cross-layer attribution, trace the same input revision, universe, dates,
strategy version and decision times from scores through target weights to
orders, fills, fees, cash and equity. Align return conventions and reconcile
the ledger. Quantify only supported differences (for example, booked fees).
If links are missing, list them and leave the residual unexplained.

### Re-evaluate a batch

- **Standard Mini batch directory** (`run.json` and `manifest.json`) —
  `joseph-copilot evaluate ./batch --target mini --output ./strategy-results`

This runs on the built-in `joseph-mini` core dependency installed with Copilot.
`doctor` reports the core `joseph-mini` version without importing optional
packages. Read the receipt, report and saved tables the successful run writes;
report the interval, portfolio return, drawdown and booked fees, and note that
fills and costs come from simulation. Check the decision timing in the manifest
for each instance. If it is unknown, flag it for confirmation. Read the per-instance warnings before
interpreting returns, including open positions at the end of the period and
unverified execution source continuity. Check each instance summary if your
installed report omits warnings. Unknown provenance requires confirmation.

For a new batch, check the producer's `doctor` output first. Native Windows
with the pinned dependencies supports reading existing results only.
For a failed `joseph batch`, match the stage to `platform_capabilities.batch_error_hints`
when available. Treat the hints as possible causes and keep the selected
inputs unchanged. Avoid sharing raw exceptions or configuration.

For an offline workflow check with simulated fills on a supported system, follow the
[Mini batch fixture](https://github.com/hanzhichao2000/joseph-mini/tree/d51de9b4b5844528472ba8f9540e7f87d9899215/examples/batch-fixture)
instructions in a fresh directory with the matching Mini version. Evaluate
the resulting `cold/` directory with `--target mini`. These synthetic futures
data test one account with two strategies. They cannot validate an ETF strategy
or explain the returns of a separate paired signal report.

For `Invalid ledger sequence or balance`, ask the producer to check that
the initial funding entry and all later dates appear in the daily records,
entries are ordered and amounts and balances are finite. The rejection alone
does not establish an arithmetic error. Keep the original ledger intact.

## Rejected input and reporting rules

Treat validation failure as a stop for scoring. If the CLI rejects an input,
quote the error, identify the affected keys or rows and explain the correction
the producer must make. Do not change or deduplicate inputs, infer dates from
prices, patch the evaluator or produce scores after a rejection.

Never recompute metrics with hand-written code, and never answer an evaluation
request by computing your own indicators when a documented CLI command or the
layer 2 Python API can produce them. If labels are absent, the CLI prints input
diagnostics only and exits non-zero: report those diagnostics and ask for
matching labels. Never substitute the demo for a real evaluation.

Lead with the actual interval, sample size and model identities, and state
whether the run is synthetic or a paired diagnostic. Rank IC is the rank
correlation between predictions and outcomes, averaged over valid months; MAE
is the average absolute prediction error; directional hit rate is the fraction
with the correct sign; group returns are average outcomes by prediction rank;
factor return is the equally weighted monthly high-minus-low spread.
Overlapping labels make these descriptive, not independent evidence. Report
undefined metrics as unavailable.

Always include a risk paragraph: disclose synthetic data when applicable,
overlapping labels, provenance and sample limitations, and what is not proven.
Never describe a diagnostic as live performance, and never infer trading
performance from factor returns or from a frictionless ideal portfolio.
