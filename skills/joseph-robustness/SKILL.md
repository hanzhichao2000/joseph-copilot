---
name: joseph-robustness
description: Analyze sensitivity and robustness of local financial predictions or strategy evidence, including parameter, horizon, cost, time-split and overlap checks. 分析预测或策略对参数、期限、成本及时间切分的敏感性、稳健性和鲁棒性。
---

# Joseph Robustness

Use the user's language. Keep inputs and results local. Start with the user's question, available runs and decision context; distinguish forecast quality from executed strategy performance. Use the free offline `joseph-copilot doctor` and paired CSV evaluator described in [Joseph Copilot's evaluation guide](../joseph-copilot/evaluation.md). If the command is missing, give the public installation line in that guide's [parent skill](../joseph-copilot/SKILL.md); do not require Mini or a service. Never fabricate inputs, runs, labels, costs, or statistical confidence.

## Choose checks before inspecting results

Record the primary reference, outcome, unit, sample and a small set of relevant perturbations and cuts with their rationale before examining comparisons. Preserve existing model identities, parameter values, input versions, timestamps, train/validation/test history and all available trials. If these were not recorded beforehand, label the analysis exploratory; do not call a previously inspected holdout independent confirmation. Do not reoptimize or search a blind grid. If runs are missing, specify the smallest useful additional runs without pretending they exist.

- **Parameters and horizons:** compare supplied fixed variants to the declared reference, using identical eligible dates where meaningful. Report differences in the same metric and units, coverage, and changes in sign or ranking; do not compare horizons as if their return definitions were identical. Different horizon labels must actually exist. The evaluator pairs models within each symbol and horizon, not across horizons; align across horizons explicitly when appropriate and disclose exclusions.
- **Execution costs:** prediction scores and factor returns do not establish trading returns. Compare only actual supplied, consistently simulated execution runs with declared fee, slippage, turnover, fill and timing assumptions. Show gross and net effects where supported. Paired forecast CSVs alone cannot answer cost sensitivity; request suitable execution evidence rather than subtracting an invented cost.
- **Overlap and time/regime:** use the supplied label entry/exit intervals to identify overlapping outcomes. For a predeclared time split, exclude boundary-crossing labels and any required training lookback/embargo; keep all assets from the same date together. Compare the same reference across predeclared time or independently specified regime cuts, stating sparse or unavailable segments. Overlapping returns and serial dependence reduce effective information; date-clustered or block-based uncertainty must preserve cross-asset dependence and use a supported, appropriate method. If unavailable, report descriptive comparisons only, not independent observations or invented intervals.
- **Exclusions and leakage:** show counts and reasons from `coverage.csv` and `exclusions.csv`, including dates lost at split boundaries and missing/invalid inputs. Check availability timestamps, point-in-time features and data revisions, training cutoff, label windows and any selection against the evaluation period; a timestamp alone does not prove no leakage. Do not fill gaps, silently drop invalid rows, or reuse an unrelated neighboring labels file. Stop on evaluator validation failure.
- **Adaptive search and holdout:** disclose all known choices, trials and selection history. If trial records or untouched holdout are lost, say the scope and effect of selection are unknown; no multiple-testing correction can be inferred from an incomplete trial count. Keep exploratory findings separate from genuinely untouched future evidence.

Read `run.json`, `metrics.csv`, `coverage.csv` and `exclusions.csv` from each successful run. Compare the effect size with the reference, sample/date coverage, instability across cuts and all relevant limitations; mark undefined values unavailable. A difference between descriptive estimates is not a significance test. Report synthetic examples as workflow checks only. For research conclusions based on executed code, deliver an executed notebook using the same evaluation code with outputs retained; HTML is optional. Preserve source files and use fresh output directories.

## Optional paired sensitivity

If Mini is already installed, check `joseph_mini.experimental.paired` for a callable `paired_sensitivity` before using it; the Copilot Mini extra may pin an older version without this experimental API. For finite paired loss vectors on a complete, equally spaced, ordered grid, with all choices predeclared, the following shows the call shape (supply the actual aligned `model_loss` and `baseline_loss`):

```python
from importlib import import_module
try:
    paired = import_module("joseph_mini.experimental.paired")
except ImportError:
    paired = None
sensitivity = getattr(paired, "paired_sensitivity", None)
if callable(sensitivity):
    result = sensitivity(model_loss, baseline_loss, lags=[0, 1], horizon=2,
                         block_length=2, trials=100, seed=7,
                         subperiods=[(0, 3), (3, 6)], rolling_window=3)
else:
    print("Paired sensitivity is unavailable; use descriptive comparisons.")
```

These settings illustrate six observations, not recommended defaults. Do not compress missing dates or treat offsets as independent; verify label intervals separately. The HAC and moving-block bootstrap intervals are pointwise and depend on assumptions, not independent confirmation. This single-series API does not cluster multiple assets by date. Do not install or upgrade Mini merely to run this check.

## Local synthetic example

In a fresh working directory with the free package installed, this makes two fixed time cuts of the built-in synthetic pair. The first cut drops labels exiting on or after April 14; the second starts at April 14, keeping the crossing labels out. The example compares the two existing demo models within each cut, using `demo_trend` as the illustrative primary reference. The synthetic data and cut were chosen for demonstration, not validation; no training or independent holdout is established.

```sh
(
set -eu
joseph-copilot doctor
python - <<'PY'
from pathlib import Path
from joseph_copilot.demo import synthetic_pair

signals, labels = synthetic_pair()
root = Path('robustness-inputs')
root.mkdir(exist_ok=False)
for name, mask in (
    ('early', labels['exit'] < '2025-04-14'),
    ('late', labels['date'] >= '2025-04-14'),
):
    part = labels.loc[mask]
    signals[signals['date'].isin(part['date'])].to_csv(root / f'{name}-signals.csv', index=False)
    part.to_csv(root / f'{name}-labels.csv', index=False)
print('Boundary-crossing label dates excluded:', len(labels) - sum(
    (labels['exit'] < '2025-04-14') | (labels['date'] >= '2025-04-14')))
PY
joseph-copilot evaluate robustness-inputs/early-signals.csv --labels robustness-inputs/early-labels.csv --output ./robustness-early
joseph-copilot evaluate robustness-inputs/late-signals.csv --labels robustness-inputs/late-labels.csv --output ./robustness-late
)
```

Read the two sets of saved tables; compare each model against `demo_trend` within each cut and compare the reference across cuts, including valid months and coverage. These are descriptive time cuts with overlapping labels inside each cut, not evidence of execution, a cost test, or an independent holdout.
