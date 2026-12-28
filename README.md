# Joseph Copilot

A free entry point for evaluating financial forecasts offline: a CLI and agent
Skills. The free path needs no private repository, subscription, vendor account
or historical cache.

- `joseph-copilot doctor` reports the free path, the bundled `joseph-mini` core
  version and which optional capabilities are installed, without importing
  optional packages or printing credentials.
- `joseph-copilot evaluate --demo` evaluates built-in synthetic signals offline
  and writes an HTML report, metric tables and a run receipt, marked synthetic.
- `joseph-copilot evaluate predictions.csv --labels outcomes.csv` evaluates your
  own signals against paired labels (Rank IC, MAE, directional hit rate, factor
  return, group returns, coverage and exclusions per model × symbol × horizon).
- `joseph-copilot evaluate ./batch --target mini` evaluates a standard Mini
  batch result using the built-in `joseph-mini` core dependency.

For directory inputs, specify `--target mini` for a Mini run or
`--target paired` for signals and labels. Passing `--labels` also selects
paired evaluation. If a check fails, correct the input and retry the same target.
If a write fails partway through, keep the partial files and select a new
`--output` directory for the retry.

The `joseph-dal` cached market-data CLI is an optional extra and degrades
honestly: a missing `dal` extra affects only market-data queries and never the
evaluation paths.

`report.html` is an export of the saved tables. When the task is a research
report whose conclusions depend on executed code, deliver an executed notebook
that calls the same evaluation code and keeps its outputs; the HTML export is
optional, and an HTML-only report is not a finished research report.

Mini evaluation reads the single account from `configuration.accounts`, or
from `configuration.portfolio.accounts` in historical results. Its configured
initial capital must match the sum of the instance ledger initial balances;
daily equity, fills and booked commissions must also reconcile. Mini v1 results
without run configuration, results with multiple accounts, and configurations
containing both account representations are rejected.

## Install

Requires Python 3.11+. Install from the public repository:

```sh
pip install "git+https://github.com/hanzhichao2000/joseph-copilot.git"
```

The unpinned command follows the repository's default branch. To install
Copilot 0.1.4 with Mini 0.6.9 and DAL 0.4.9, select the release tag:

```sh
pip install "git+https://github.com/hanzhichao2000/joseph-copilot.git@v0.1.4"
```

DAL 0.4.9 has two **BREAKING** changes for Lake writers. Rebuild older
execution-terms backfill plans that lack `catalog_binding`. Cumulative
publications must retain the entire parent scope. Existing fixed snapshots
can still be read without reloading the Lake.

Mini 0.6.5 removes `ComposedDecision.decision_timing`. Upgrade readers
before sharing new composed decision results. The timing and look-ahead
fields can both be null. Check the gateway configuration for execution
timing. The existing ledger reconciliation checks still apply.

`joseph-mini` is a required core dependency (pinned to a released tag, like the
other Joseph packages); Mini batch and paired signal evaluation are included in
the standard install command above.

Optional extras:

```sh
pip install "joseph-copilot[dal] @ git+https://github.com/hanzhichao2000/joseph-copilot.git"   # cached market-data CLI
```

## Quickstart

```sh
joseph-copilot doctor
joseph-copilot evaluate --demo --output ./demo-results
```

Open `./demo-results/report.html`, and read `metrics.csv` and `run.json`. The
demo data are synthetic: they verify the installation and the evaluation flow,
not any real predictive or trading performance.

## Guided research

The Python package runs the CLI and ships the Skill files. To make the Skill
discoverable by Codex in one project, start in a new research directory on
Linux or macOS and use a local environment.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install "git+https://github.com/hanzhichao2000/joseph-copilot.git"
mkdir -p .agents/skills
src=.venv/share/joseph-copilot/skills/joseph-copilot
test -f "$src/lesson.md" && test ! -e .agents/skills/joseph-copilot && cp -R "$src" .agents/skills/
src=.venv/share/joseph-copilot/skills/joseph-robustness
test -f "$src/SKILL.md" && test ! -e .agents/skills/joseph-robustness && cp -R "$src" .agents/skills/
```

Open the directory in a fresh Codex session. Check for `joseph-copilot` in the
Skill list and try **$joseph-copilot teach me ETF momentum**. In another fresh
session try **Walk me through an ETF momentum backtest in Jupyter**. Check
that the agent opens the lesson and offers a learning mode. If discovery fails,
verify the local copy includes [SKILL.md](skills/joseph-copilot/SKILL.md) and
its sibling guides referenced by SKILL.md, then reopen the project. Other hosts can read the
files directly.

For sensitivity and robustness, try **$joseph-robustness compare these forecasts across time splits**. The [robustness skill](skills/joseph-robustness/SKILL.md) includes a local synthetic example and explains the limits of cost and overlap checks. Copy both skills so their crosslinks work.

The [Pilot walkthrough](https://github.com/hanzhichao2000/joseph-pilot/blob/main/notebooks/dual-momentum/README.md)
describes the notebook environments. Choose the synthetic lesson to practice
without a market account. See [data access](skills/joseph-copilot/data.md)
before considering historical data.

## Evaluate your own forecasts

```sh
joseph-copilot evaluate predictions.csv --labels outcomes.csv --output ./signal-results
```

`predictions.csv` (seven columns):

```csv
date,available_at,symbol,score,horizon,model_id,fold
```

`outcomes.csv`:

```csv
date,symbol,horizon,entry,exit,actual
```

Use ISO dates (`date < entry < exit`), positive whole-session horizons and
decimal returns. One signal per model, symbol, date and horizon; one independent
label per symbol, date and horizon. Duplicate keys and invalid dates are
rejected with the offending rows; without labels you get input diagnostics
only, never scores.

Labels may omit `symbol` and `horizon` when the signals contain a single
series; they are filled from the signals. Optional `return_definition` and
`label_version` columns may be supplied together as provenance. `available_at`
must be blank or a timezone-qualified ISO timestamp.

Non-finite `score` or `actual` values (`NaN`, `inf`, `-inf`) are dropped from
scoring and listed as `non_finite_pair` rows in `exclusions.csv` rather than
rejecting the file; non-numeric text and structural errors still fail. High/low
groups default to `equal_month` (valid calendar months averaged equally); the
Python `joseph_copilot.generic.run(..., grouping="pooled")` entry offers pooled
midpoint halves as a diagnostic option. ICIR is mean monthly IC divided by sample
standard deviation (`ddof=1`) when that deviation exceeds `1e-12`, else missing.

When `--labels` is omitted, the CLI uses a `labels.csv` next to the signals
file (or inside the directory). Confirm it belongs to the same series before
relying on it. If file access is denied, the CLI explains how to restore access
or run the free synthetic demo with a writable output directory.

## Contributing

Run `python3 -I tools/check_public.py` from the repository root after staging
changes. CI and the pre-push hook check the Git index against the explicit
file list in that script, a 400-line limit per file (1,200 for the generated
`uv.lock`), and the nonempty literal list in `keywords/public-boundary.txt`.
New files require an explicit entry. Only regular UTF-8 text files are allowed.

## License

Apache-2.0
