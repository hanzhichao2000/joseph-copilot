# Joseph Copilot

A free entry point for evaluating financial forecasts offline: a CLI and agent
Skills. The free path needs no private repository, subscription, vendor account
or historical cache.

## Start with 四宽基趋势轮动

> 带我用四宽基趋势轮动学习真实历史模拟。先讲思路，再检查我已有的材料。

[跟着教程从问题走到复评](skills/joseph-copilot/SKILL.md#four-etf-rotation)。
在四只宽基 ETF 之间调整持仓时，如何分清选强的效果和退出的代价？
先想想退出后可能避开的下跌和错过的反弹，再看账户里实际发生了什么。

- 没有数据也能开始。先写下要比较的问题，列出缺少的规则和证据。不能用合成演示替代真实历史。
- 有用户指定的授权可信工作区时，核验源码、锁定环境和数据，按工作区
  `README.md` 读取规则和实际命令，先预检再另目录模拟。安装不附带行情或策略运行器。
- 已有完整单账户 Mini 结果时，从原 `manifest.json` 和配置核对策略身份，用已核验的 Copilot 复评。
  `joseph-copilot evaluate <目录>/mini --target mini --output <新目录>`
  （替换尖括号路径）。读新目录的 `run.json` 核对区间和实例数，再看 `report.html`。
  行情和原始账户只留本地。

## Pick a first task

**Only have an idea?** Start in your own words, even without data.
[强势 ETF 可能继续上涨，但大盘转弱时想退出](skills/joseph-copilot/SKILL.md#etf-example)
shows how to test selection and exit separately. See the
[capability matrix by revision and goal](skills/joseph-copilot/SKILL.md#capability-matrix)
for Skills, required inputs, permissions, platforms, examples and recovery.
The v0.1.5 tag ships Copilot and Robustness. Commit `66ba6578` also ships
Batch preflight. Check the full commit because both report package version 0.1.5.

| Your goal | What you need | What you can check |
|---|---|---|
| Verify the installation | Copilot alone, offline after setup | Synthetic report with `evaluate --demo` |
| Evaluate real forecasts | Your authorized predictions and independently sourced outcomes | [Paired report](#evaluate-your-own-forecasts), sample coverage and exclusions |
| Review an account | A completed single-account Mini batch | Recorded costs, fills and account performance with `--target mini` |
| Start with daily observations | Your authorized data and the method that generated your forecasts | [Input checklist](skills/joseph-copilot/data.md) before evaluation |
| Explore advanced data or tick simulation | Subscription planned | Outside the free installation |

No historical prices or data subscriptions are bundled. Check `doctor` and
`evaluate --help` in your installed version before following the examples.
The default v0.1.5 installation predates the factor CLI and ideal portfolio
wrappers shown below. For those entries select a commit that includes them.

## Ask your agent to get started

Give your agent this public repository address and a request, even if the Skill
is not installed yet:

> Install Joseph Copilot from https://github.com/hanzhichao2000/joseph-copilot
> in an isolated environment. Select a verified full public commit containing
> the Four ETF rotation guide. Follow INSTALL.md, check Skill discovery and
> start the conceptual lesson. Skip the optional synthetic installation self-check.

To upgrade instead, say “Upgrade my Joseph Copilot installation from this
repository; check my current version and follow the latest INSTALL.md.” Choose
a release commit for a reproducible version, or explicitly choose a full commit
from the default branch for newer changes. Before upgrading, record the old
interpreter, full commit and Skill source and choose the new full commit
explicitly; the default release is not an implicit upgrade target. An upgrade
may change dependencies; review the release notes below.

For ordinary evaluation, say “Evaluate my local predictions and labels with
Joseph Copilot.” This is not permission to install or upgrade software. If a
prerequisite is missing, the agent should explain it and ask before installing.

[INSTALL.md](https://github.com/hanzhichao2000/joseph-copilot/blob/main/INSTALL.md) is the setup and recovery guide. Installation needs
permission to access the public source and dependencies and to write to the
chosen isolated environment and output directory. Reuse the host's Skill
installer when available, checking the source and selected revision. If the host
cannot register Skills automatically, follow its manual import instructions;
preparing files alone does not prove the host loaded them. Verify discovery in
a fresh session, and report only the files prepared if loading cannot be checked.

Command names below use `joseph-copilot` as shorthand; use the recorded
interpreter as shown in Quickstart, including in a fresh host session.

- `joseph-copilot doctor` reports the free path, the bundled `joseph-mini` core
  version, the three evaluation layers and which optional capabilities are
  installed, without importing optional packages or printing credentials.
  `free_path` covers offline evaluation. The `funded_account` check covers
  reading existing results. Before generating a batch, check
  `platform_capabilities.batch_generation` and its `reason`.
- `joseph-copilot evaluate --demo` evaluates built-in synthetic paired signals
  offline and writes an HTML report, metric tables and a run receipt, marked
  synthetic. The demo covers only layer 1 paired signals and labels.
- `joseph-copilot evaluate predictions.csv --labels outcomes.csv` evaluates your
  own signals against paired labels (layer 1: Rank IC, MAE, directional hit
  rate, factor return, group returns, coverage and exclusions per model × symbol × horizon).
- `joseph-copilot evaluate factor.csv --target factor --mode cross_sectional`
  evaluates factor samples in one of three modes (`cross_sectional`,
  `time_series`, `event_strength`) and writes factor diagnostic tables and a
  run receipt (layer 1: Rank IC, ICIR, directional return and spread bps per
  period).
- Layer 2 ideal portfolio is a Python API, not a CLI target:
  `joseph_copilot.strategy.evaluate_portfolio(weights, returns)` and
  `evaluate_equal_weight(eligible, levels)` delegate to the installed
  `joseph-mini` analytics core and use its `strategy_evaluation.evaluate_series` for NAV metrics.
- `joseph-copilot evaluate ./batch --target mini` evaluates a standard Mini
  batch result (layer 3 funded account) using the built-in `joseph-mini` core dependency.

The three layers stay separate; never present one layer's numbers as another's:

| Layer | Question | Entry |
|---|---|---|
| 1 Signal / Factor | Do scores rank or predict forward returns? | `--target paired`, `--demo`, `--target factor --mode ...` |
| 2 Ideal portfolio | What would frictionless weights earn? | Python API `joseph_copilot.strategy.evaluate_portfolio` / `evaluate_equal_weight` |
| 3 Funded account | What did a whole-lot account earn after fees and cash constraints? | `--target mini` |

For directory inputs, specify `--target mini` for a Mini run or
`--target paired` for signals and labels. Passing `--labels` selects paired
evaluation and `--mode` selects factor evaluation. If a check fails, correct the
input and retry the same target. If a write fails partway through, keep the
partial files and select a new `--output` directory for the retry.

The `joseph-dal` cached market-data CLI is an optional extra and degrades
honestly: a missing `dal` extra affects only market-data queries and never the
evaluation paths.

Where an entry writes `report.html` (paired and Mini), it is an export of the
saved tables. The paired report includes built-in script-free SVG charts:
monthly Rank IC bars, a cumulative Rank IC curve, a high/low group return
comparison, a signal-vs-return scatter and a standardized time series.
The scatter and time series follow Mini's paired observations. A month with
undefined Rank IC can still contain valid pairs. Mismatched model dates or
sample counts stop the export. The saved tables remain
the source of truth. Synthetic demo outputs carry a
`SYNTHETIC — workflow check only` marker on every metric table. When the task
is a research report whose conclusions depend on executed code, deliver an executed notebook
that calls the same evaluation code and keeps its outputs; the HTML export is
optional, and an HTML-only report is not a finished research report.

With only a report, interpret the displayed results. For re-evaluation,
obtain the complete standard Mini batch directory including `run.json`,
`manifest.json` and referenced artifacts. See the [evidence required for
attribution](skills/joseph-copilot/evaluation.md#account-evidence).

Mini evaluation reads the single account from `configuration.accounts`, or
from `configuration.portfolio.accounts` in historical results. Its configured
initial capital must match the sum of the instance ledger initial balances;
daily equity, fills and booked commissions must also reconcile. Mini v1 results
without run configuration, results with multiple accounts, and configurations
containing both account representations are rejected.

## Install

Requires Python 3.11+, Git and an isolated environment with pip (or a
compatible existing environment tool). Follow the latest public
[installation guide](https://github.com/hanzhichao2000/joseph-copilot/blob/main/INSTALL.md)
for setup, version selection and recovery. The guide selects release v0.1.5 by
its full commit by default; specify a different full commit only when desired.
This release includes the guide, report charts and synthetic-demo markers.
Mini 0.6.11 is required. The DAL extra selects DAL 0.4.10.
On native Windows you can run the demo and read a completed Mini batch.
Generating a batch with these dependencies requires POSIX shared-file and
cache operations. See [Batch diagnostics](INSTALL.md#batch-diagnostics).
The new doctor fields and WorkBuddy options require a revision that includes
them. The default v0.1.5 release predates these changes.

DAL 0.4.9 has two **BREAKING** changes for Lake writers. Rebuild older
execution-terms backfill plans that lack `catalog_binding`. Cumulative
publications must retain the entire parent scope. Existing fixed snapshots
can still be read without reloading the Lake.

Mini 0.6.5 removes `ComposedDecision.decision_timing`. Upgrade readers
before sharing new composed decision results. The timing and look-ahead
fields can both be null. Check the gateway configuration for execution
timing. The existing ledger reconciliation checks still apply.

`joseph-mini` is a required core dependency (pinned to a released tag, like the
other Joseph packages); Mini batch result reading and paired signal evaluation are included in
the standard installation.

The optional `dal` extra is separate from the free installation; install it
only when needed, in a new isolated environment pinned to the same full commit.
The core dependency diagnostic may display
`pip install "git+https://github.com/hanzhichao2000/joseph-copilot.git"`.
The optional-capability diagnostic currently displays the unpinned example
`pip install "joseph-copilot[dal] @ git+https://github.com/hanzhichao2000/joseph-copilot.git"`;
use the selected full commit and isolated environment instead of that example.

## Quickstart

Start with [the rotation guide](skills/joseph-copilot/SKILL.md#four-etf-rotation).
For existing results, run doctor below, then use the Mini command above.
The pinned v0.1.5 Skill predates this lesson.

Use the absolute interpreter recorded and verified by the installation guide.
In each new host session, verify its commit and the loaded Skill source match
as described in the guide before running commands. Replace the example paths
below with the recorded interpreter path; these are alternatives by platform.
Bare `joseph-copilot` commands elsewhere, including in older Skills, are
shorthand for this interpreter invocation.

macOS or Linux:

```sh
export COPILOT_PY='/absolute/path/to/verified/venv/bin/python'
"$COPILOT_PY" -I -X utf8 -m joseph_copilot.copilot doctor
```

Windows PowerShell:

```powershell
$env:COPILOT_PY = 'C:\absolute\path\to\verified\venv\Scripts\python.exe'
& $env:COPILOT_PY -I -X utf8 -m joseph_copilot.copilot doctor
if ($LASTEXITCODE -ne 0) { throw 'Doctor failed' }
```

Only for an explicit installation self-check, replace `doctor` with
`evaluate --demo --output ./demo-results`. Open `./demo-results/report.html`, and read `metrics.csv` and `run.json`. The
demo data are synthetic: they verify the installation and the evaluation flow,
not any real predictive or trading performance.

## Guided research

The Python package runs the CLI and ships the Skill files. Follow
[INSTALL.md](https://github.com/hanzhichao2000/joseph-copilot/blob/main/INSTALL.md) to install the four main Skill files from the same
revision as the package and, optionally, the related Skills available at that revision. Use the host's
existing installer where available. If manual import is needed, use the host's
instructions and verify discovery in a fresh session before claiming it loaded.
Try **Walk me through an ETF momentum backtest in
Jupyter** after discovery. Check that the agent opens the lesson and offers a
learning mode.

For a new Mini run, select a commit containing [the Batch preflight Skill](skills/joseph-batch-preflight/SKILL.md) and its matching dependencies. Ask **$joseph-batch-preflight check my Batch YAML and real DAL inputs before replay**. The Skill includes a public offline fixture walkthrough. The default v0.1.5 release predates this Skill.

For sensitivity and robustness, try **$joseph-robustness compare these forecasts across time splits**. The [robustness skill](skills/joseph-robustness/SKILL.md) includes a local synthetic example and explains the limits of cost and overlap checks. Install both skills so their crosslinks work.

The [Pilot walkthrough](https://github.com/hanzhichao2000/joseph-pilot/blob/main/notebooks/dual-momentum/README.md)
describes the notebook environments. Use this separate course only when requested. See [data access](skills/joseph-copilot/data.md)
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

Empty fields and literal `NaN` are treated as missing in the two numeric
columns below. Invalid text reports the filename, physical starting line
(header on line 1) and column. A non-finite score leaves the other models on that
date `unpaired`. Without common finite dates, evaluation fails.

Non-finite `score` or `actual` values (`NaN`, `inf`, `-inf`) are dropped from
scoring and listed as `non_finite_pair` rows in `exclusions.csv` rather than
rejecting the file; non-numeric text and structural errors still fail. High/low
groups default to `equal_month` (valid calendar months averaged equally); the
Python `joseph_copilot.generic.run(..., grouping="pooled")` entry offers pooled
midpoint halves as a diagnostic option. ICIR is mean monthly IC divided by sample
standard deviation (`ddof=1`) when that deviation exceeds `1e-12`, else missing.

When `--labels` is omitted, the CLI uses a `labels.csv` next to the signals
file (or inside the directory). With predictions alone, inspect the input
without invoking automatic lookup. Get confirmation of the matching labels
and their provenance before scoring with explicit `--labels`.
If file access is denied, restore authorized access before retrying.

### Factor samples (layer 1, `--target factor`)

`factor.csv` needs `timestamp,score,forward_return`, plus `symbol` for
`cross_sectional` and `direction` (`+1`/`-1`) for `event_strength`:

```sh
joseph-copilot evaluate factor.csv --target factor --mode cross_sectional --output ./factor-results
```

Outputs: `summary.csv`, `periods.csv` and `run.json`. The factor CLI writes
tables and a receipt only; reusable factor display stays in Mini experimental.
Non-finite score/return pairs are dropped and counted as `non_finite_dropped`;
bps means basis points (1 bp = 0.01%). See [the evaluation
guide](skills/joseph-copilot/evaluation.md) for every column and metric.

### Ideal portfolio (layer 2, Python API)

The CLI intentionally has no layer 2 command. Use the installed `joseph-mini`
analytics core through the thin `joseph_copilot.strategy` entry points:

```python
from joseph_copilot.strategy import evaluate_equal_weight, evaluate_portfolio

result = evaluate_portfolio(weights, returns)     # wide DataFrames indexed by date
result = evaluate_equal_weight(eligible, levels)  # boolean membership + total-return levels
```

Both are frictionless (fractional shares, no fees, lots or cash constraints) and
return `metrics`, `annual` and `curves` with `mode="frictionless"`. They are not
a funded account; use `--target mini` for whole-lot fills, fees and cash
constraints.

## Locked dependency evidence summary

This offline matrix describes public declarations from dependencies pinned in `uv.lock`.
Unknown means no matching evidence is supplied here; it is not a rejection.
The installed `doctor` reports local availability separately. A preflight is not
proof of a fill or execution. This summary does not verify combinations.

<!-- capability-matrix:start -->
| DAL registry ID | Schema version |
|---|---|
| `corporate-action` | `1` |
| `customized-data` | `local-daily-v2` |
| `execution-costs` | `1` |
| `execution-terms` | `1` |
| `future-bar` | `2` |
| `future-bar-minute` | `1` |
| `future-contract-authority` | `1` |
| `future-contract-catalog` | `2` |
| `future-member-positions` | `1` |
| `futures_open` | `1` |
| `index-constituents` | `1` |
| `security-status` | `1` |
| `spot-bar` | `1` |
| `spot-bar-minute` | `1` |
| `trading-calendar` | `1` |

DAL provider coverage and historical visibility: unknown.
Mini checks declared inputs and the selected gateway before execution; execution verification remains unknown. Preflight does not prove a fill.
<!-- capability-matrix:end -->

## Contributing

Run `python3 -I tools/check_public.py` from the repository root after staging
changes. CI and the pre-push hook check the Git index against the explicit
file list in that script, a 400-line limit per file (1,200 for the generated
`uv.lock`), and the nonempty literal list in `keywords/public-boundary.txt`.
New files require an explicit entry. Only regular UTF-8 text files are allowed.

The dependency matrix is checked offline with
`python3 -I tools/capability_matrix.py`; use `--write` to regenerate its JSON
and marked README section. The checked-in public source snapshots are exact
files from the commits named in `capability-sources/manifest.json`. The manifest
accepts only the two listed public repositories and source paths, and numeric
three-part component versions. Its source identities must match `uv.lock` and
its SHA-256 values must match the snapshots. The `[tool.capability-matrix]`
configuration binds the protocol, projection profile and complete lock digest.
Changing a pin requires reviewing the public sources, hashes and extraction.
The DAL rows describe registry schemas, not provider coverage. Mini preflight
checks declarations and gateway hooks, not fills or execution verification.
The checked-in snapshots and lock are sufficient offline; private evidence
belongs in a separately controlled projection, never here. The matrix checker
validates every row in the marked DAL source directory and the generated JSON
and README region; it does not review other README text or all public content.
The public file checker scans the complete Git index for allowed paths, line
limits and configured literal terms; it does not replace semantic public review.
On a source update, verify the upstream commit and snapshot independently, review
all source content and extraction rules, update the manifest and configuration
lock digest, regenerate, and review the entire candidate. For release handoff,
record independently reviewed baseline and target manifest digests. The offline
checker cannot authenticate an upstream commit from the snapshot and manifest;
hash updates alone do not establish provenance. The checked-in
`capability-sources/public-values.json` is a fixed, reviewable public value
boundary, not a capability registry: rows may omit retired IDs but each ID and
schema version pair must be explicitly listed, with each version list sorted
and free of duplicates. Each component version and full commit must also match an approved pair for that component. A new version,
including a numeric version, needs a separately reviewed policy update and
corresponding checker digest update. The offline checker pins the policy bytes by SHA-256;
a new source or manifest digest cannot approve new values automatically.

## License

Apache-2.0
