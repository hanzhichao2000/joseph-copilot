---
name: joseph-robustness
description: Analyze sensitivity and robustness of local financial predictions or strategy evidence, including parameter, horizon, cost, time-split and overlap checks. 分析预测或策略对参数、期限、成本及时间切分的敏感性、稳健性和鲁棒性。
---

# Joseph Robustness

Use the user's language. Keep inputs and results local. Start with the user's question, available runs and decision context; distinguish forecast quality from executed strategy performance. Use the free offline `joseph-copilot doctor` and paired CSV evaluator described in [Joseph Copilot's evaluation guide](../joseph-copilot/evaluation.md). If the command is missing, follow [Access and installation](../joseph-copilot/SKILL.md#access-and-installation) when the user explicitly authorizes installation or upgrade; do not require a separate Mini installation or a service. Bare `python` and `joseph-copilot` commands below are shorthand: use the same verified absolute interpreter with `-I -X utf8` for Python and with `-I -X utf8 -m joseph_copilot.copilot` for the matching CLI. Never fabricate inputs, runs, labels, costs, or statistical confidence.

## Choose checks before inspecting results

Record the primary reference, outcome, unit, sample and a small set of relevant perturbations and cuts with their rationale before examining comparisons. Preserve existing model identities, parameter values, input versions, timestamps, train/validation/test history and all available trials. If these were not recorded beforehand, label the analysis exploratory; do not call a previously inspected holdout independent confirmation. Do not reoptimize or search a blind grid. If runs are missing, specify the smallest useful additional runs without pretending they exist.

- **Parameters and horizons:** compare supplied fixed variants to the declared reference, using identical eligible dates where meaningful. Report differences in the same metric and units, coverage, and changes in sign or ranking; do not compare horizons as if their return definitions were identical. Different horizon labels must actually exist. The evaluator pairs models within each symbol and horizon, not across horizons; align across horizons explicitly when appropriate and disclose exclusions.
- **Execution costs:** prediction scores and factor returns do not establish trading returns. Compare only actual supplied, consistently simulated execution runs with declared fee, slippage, turnover, fill and timing assumptions. Show gross and net effects where supported. Paired forecast CSVs alone cannot answer cost sensitivity; request suitable execution evidence rather than subtracting an invented cost.
- **Overlap and time/regime:** use the supplied label entry/exit intervals to identify overlapping outcomes. For a predeclared time split, exclude boundary-crossing labels and any required training lookback/embargo; keep all assets from the same date together. Compare the same reference across predeclared time or independently specified regime cuts, stating sparse or unavailable segments. Overlapping returns and serial dependence reduce effective information; date-clustered or block-based uncertainty must preserve cross-asset dependence and use a supported, appropriate method. If unavailable, report descriptive comparisons only, not independent observations or invented intervals.
- **Exclusions and leakage:** show counts and reasons from the run's coverage and exclusion tables, including dates lost at split boundaries and missing/invalid inputs. Check availability timestamps, point-in-time features and data revisions, training cutoff, label windows and any selection against the evaluation period; a timestamp alone does not prove no leakage. Do not fill gaps, silently drop invalid rows, or reuse an unrelated neighboring labels file. Stop on evaluator validation failure.
- **Adaptive search and holdout:** disclose all known choices, trials and selection history. If trial records or untouched holdout are lost, say the scope and effect of selection are unknown; no multiple-testing correction can be inferred from an incomplete trial count. Keep exploratory findings separate from genuinely untouched future evidence.

Read the receipt, report and saved tables each successful run actually provides (today the paired evaluator writes `run.json`, `metrics.csv`, `coverage.csv` and `exclusions.csv`); if an expected table or column is absent or renamed, mark it unavailable instead of assuming its contents. Compare the effect size with the reference, sample/date coverage, instability across cuts and all relevant limitations; mark undefined values unavailable. A difference between descriptive estimates is not a significance test. Report synthetic examples as workflow checks only. For research conclusions based on executed code, deliver an executed notebook using the same evaluation code with outputs retained; HTML is optional. Preserve source files and use fresh output directories.

## Optional paired sensitivity

If Mini is already installed, look for its paired-sensitivity capability and consult the installed version's own documentation and signature before calling it; an experimental API can appear, change or disappear between revisions. Use it only when its inputs, parameter meanings and statistical assumptions fit the available aligned data and the predeclared analysis — an importable name alone proves none of these. If the capability is unavailable or its semantics do not fit, report descriptive comparisons only. Do not install or upgrade Mini merely to run this check.

Whatever the implementation, do not compress missing dates or treat offsets as independent; verify label intervals separately. Intervals such as HAC or moving-block bootstrap are pointwise and depend on assumptions, not independent confirmation. Check whether the installed implementation supports clustering multiple assets by date; if it does not, per-series intervals are not joint evidence.

## Local synthetic example

In a fresh working directory with the free package installed, this derives one declared split from the current synthetic dates and prints it together with the reference model chosen from the available models, then evaluates the two cuts with the same paired evaluator. Labels crossing the split stay out of both cuts; an empty fixture or a cut without usable observations stops the example with an explanation, and the evaluator's own validation remains the subsequent pairing check. The synthetic data, split and reference are chosen for demonstration, not validation; no training or independent holdout is established.

```sh
(
set -eu
joseph-copilot doctor
python - <<'PY'
from pathlib import Path
from joseph_copilot.demo import synthetic_pair

signals, labels = synthetic_pair()
if labels.empty or signals.empty:
    raise SystemExit('The synthetic fixture has no observations; stop and report the fixture version.')
root = Path('robustness-inputs')
root.mkdir(exist_ok=False)
days = sorted(labels['date'].unique())
split = days[len(days) // 2]
reference = sorted(signals['model_id'].unique())[0]
print('Declared split date:', split)
print('Reference model:', reference)
for name, mask in (
    ('early', labels['exit'] < split),
    ('late', labels['date'] >= split),
):
    part = labels.loc[mask]
    if part.empty:
        raise SystemExit(f'No usable observations in the {name} cut; adjust the split.')
    signals[signals['date'].isin(part['date'])].to_csv(root / f'{name}-signals.csv', index=False)
    part.to_csv(root / f'{name}-labels.csv', index=False)
print('Boundary-crossing label dates excluded:', len(labels) - sum(
    (labels['exit'] < split) | (labels['date'] >= split)))
PY
joseph-copilot evaluate robustness-inputs/early-signals.csv --labels robustness-inputs/early-labels.csv --output ./robustness-early
joseph-copilot evaluate robustness-inputs/late-signals.csv --labels robustness-inputs/late-labels.csv --output ./robustness-late
)
```

Read the two sets of saved tables; compare each model against the printed reference model within each cut and compare the reference across cuts, including valid months and coverage. These are descriptive time cuts with overlapping labels inside each cut, not evidence of execution, a cost test, or an independent holdout.
