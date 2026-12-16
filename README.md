# Joseph Copilot

A free entry point for evaluating financial forecasts offline: one CLI and one
Skill. The free path needs no private repository, subscription, vendor account
or historical cache.

- `joseph-copilot doctor` reports the free path and which optional capabilities
  are installed, without importing them or printing credentials.
- `joseph-copilot evaluate --demo` evaluates built-in synthetic signals offline
  and writes an HTML report, metric tables and a run receipt, marked synthetic.
- `joseph-copilot evaluate predictions.csv --labels outcomes.csv` evaluates your
  own signals against paired labels (Rank IC, MAE, directional hit rate, factor
  return, group returns, coverage and exclusions per model × symbol × horizon).
- `joseph-copilot evaluate <Mini batch directory>` evaluates a standard Mini
  batch result, when the optional `joseph-mini` dependency is installed.

Optional capabilities degrade honestly: a missing optional dependency affects
only its own operation and never the free path.

## Install

Requires Python 3.11+. Until the first PyPI release, install from the public
repository:

```sh
pip install "git+https://github.com/hanzhichao2000/joseph-copilot.git"
```

Optional extras:

```sh
pip install "joseph-copilot[mini] @ git+https://github.com/hanzhichao2000/joseph-copilot.git"  # Mini batch evaluation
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

When `--labels` is omitted, the CLI uses a `labels.csv` next to the signals
file (or inside the directory). Confirm it belongs to the same series before
relying on it.

## Contributing

Run `python3 -I tools/check_public.py` from the repository root after staging
changes. CI and the pre-push hook check the Git index against the explicit
file list in that script, a 400-line limit per file (1,200 for the generated
`uv.lock`), and the nonempty literal list in `keywords/public-boundary.txt`.
New files require an explicit entry. Only regular UTF-8 text files are allowed.

## License

Apache-2.0
