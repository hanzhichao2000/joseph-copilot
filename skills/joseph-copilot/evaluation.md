# Evaluate the user's own forecasts

Choose the command matching the input:

For a directory, specify `--target paired` or `--target mini`; `--labels` also explicitly selects paired evaluation. If the target is unclear, ask the user instead of inferring it from directory contents. Validate the inputs for that target; on failure, correct the input and retry the same target, without switching evaluation tasks.

- **Paired CSV files** — `joseph-copilot evaluate predictions.csv --labels outcomes.csv --output ./signal-results`
- **One directory with signals.csv and labels.csv** — `joseph-copilot evaluate ./experiment --target paired --output ./signal-results`
- **Standard Mini batch directory** (run.json and manifest.json) — `joseph-copilot evaluate ./batch --target mini --output ./strategy-results`; this runs on the built-in `joseph-mini` core dependency installed with Copilot. `doctor` reports the core `joseph-mini` version without importing optional packages.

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

Treat validation failure as a stop for scoring. If the CLI rejects either input,
quote the error, identify the affected keys or rows and explain the correction
the producer must make. Do not change or deduplicate inputs, infer dates from
prices, patch the evaluator or produce scores after a rejection.

Never recompute metrics with hand-written code, and never answer an evaluation
request by computing your own indicators when the CLI can produce them. If the
CLI cannot answer, report the missing capability or input instead of
substituting your own calculation.

If labels are absent, the CLI prints input diagnostics only and exits non-zero:
report those diagnostics and ask for matching labels. Never substitute the demo
for a real evaluation.

## Explain the result

Read the receipt, report and saved tables the successful run actually writes,
using the installed version's documented output layout. Link the local HTML
and use the saved tables for follow-up comparisons; the HTML is an export of
those tables. For a research-report task, also deliver an executed notebook
that calls the same evaluation code and retains its outputs, because an
HTML-only report is not a finished research report. Lead with the actual
interval, sample size, model identities and whether the run is synthetic or a
paired diagnostic.

Present a table per model × symbol × horizon with the metrics and coverage the
run actually provides — currently Rank IC, MAE, directional hit rate, factor
return, group returns, valid months, coverage and exclusions. If an expected
metric or table is absent or renamed, mark it unavailable and never infer it.
The definitions below describe the current evaluator; confirm the installed
version's documented semantics and units before interpreting them.
Rank IC is the rank correlation between predictions and outcomes, averaged over
valid months; MAE is the average absolute prediction error; directional hit
rate is the fraction with the correct sign; group returns are average outcomes
by prediction rank; factor return is the equally weighted monthly high-minus-low
spread. Overlapping labels make these descriptive, not independent evidence.
Report undefined metrics as unavailable.

Always include a risk paragraph: disclose synthetic data when applicable,
overlapping labels, provenance and sample limitations, and what is not proven.
Never describe a diagnostic as live performance, and never infer trading
performance from factor returns. For Mini batch results, report the interval,
portfolio return, drawdown and booked fees, and note that fills and costs come
from simulation.
