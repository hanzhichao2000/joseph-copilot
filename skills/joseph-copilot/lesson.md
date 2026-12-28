# Teach an ETF replication

Ask once, in the learner's language, whether to teach from scratch, replay
quickly, or demonstrate without an account. Reuse choices already given.
For a fast replay summarize each stage and pause only for unresolved decisions.
For a first lesson pause after each notebook. For a no-account demo use only
synthetic inputs and skip credential setup.

The free offline path is a smoke test, not a substitute for the five notebooks:
`evaluate --demo` only proves that the installation and the evaluation flow
work, and its report is labelled `SYNTHETIC — workflow check only`. The
notebooks in "Run the five notebooks" need local historical inputs and are not
available on the free path; if they are missing, say so and keep the lesson on
the synthetic material below (and, optionally, the learner's own synthetic
predictions CSV through the evaluation guide) instead of claiming the notebooks
ran.

## Prepare a workspace

1. Explain the next commands. In a new research directory reuse an isolated
   Python 3.11+ environment or create one with `python3 -m venv .venv` and
   `. .venv/bin/activate` on Linux or macOS. Install Copilot as in SKILL.md
   if missing. Run doctor and the offline demo there. Time the first readable
   report and explain what the synthetic rows represent.
2. For a China ETF request, go directly to [Pilot's China ETF guide](https://github.com/hanzhichao2000/joseph-pilot/blob/main/notebooks/dual-momentum/china-etf/README.md).
   For another market, use [Pilot's market choices and environment instructions](https://github.com/hanzhichao2000/joseph-pilot/blob/main/notebooks/dual-momentum/README.md) and the selected market's guide; do not assume China or GEM.
   Work on a local copy of the whole guide with its modules and source notes.
   Use the specified interpreter for each stage. Do not mix dependency pins
   or install Joseph into the independent environment. If a module is missing,
   check the kernel's `sys.executable`, restore the guide's environment and
   restart that kernel. Stop at a missing public dependency.
3. Start with the walkthrough's supported first example. Use the same
   [progress note](SKILL.md#resume-across-sessions) for the strategy, code version,
   data mode and permitted revision, symbols, dates, costs, parameters, last
   successful notebook and next decision, plus the learner's goal, learning
   mode, input/output paths, evidence and any blocker. Mark unknowns as unknown.
   Resume from the note and referenced files after a stop, confirming missing or
   changed facts. Paths are inputs to the original goal. If recovery or a stage
   fails, keep that goal and progress, explain the blocker and retry the affected
   step when resolved. Recheck affected stages if inputs or versions change.
   Never overwrite a learner's prior run or store secrets or restricted outputs.

## One synthetic China ETF rebalance across five lessons

Use this small made-up example to orient the learner before opening the China
ETF notebooks. It is arithmetic for teaching, not market history, a notebook
result, or evidence of investment performance. The fund codes identify the
teaching universe; all figures and dates here are synthetic. Do not substitute
it for a notebook run or claim that a notebook implements this tiny example.

At the review close on 2025-01-02, assume the 180-session total-return scores
for 510050 and 510300 are +10% and +5%, respectively, and these are the only
eligible funds. Both pass a zero threshold; Top1 selects 510050 at 100%. The
next session close is the entry close. Assume both are tradable, no dividends,
no taxes or slippage, and a 5 basis point buy fee. The later comparison is a
single holding interval, not an annualized result. The separate +3% synthetic
benchmark below is invented for this illustration, not Pilot Equal_weight.
One interval cannot establish maximum drawdown; that requires a NAV time series.

| Same rebalance | Synthetic observation | What it teaches |
|---|---|---|
| Factor | After the entry close, 510050 returns +2% and 510300 +3%. The earlier +10%/+5% ranking is reversed; with just two funds, the cross-sectional rank correlation is -1 for this one observation. | A high score is a prediction to check, not a realized account return or proof of predictive ability. |
| Ideal portfolio | 100% in 510050 earns +2% after entry, with fractional exposure and no costs or execution restrictions. | The ideal return excludes trading frictions. |
| Funded account | Start with 1,000 yuan cash, buy 99 whole shares at the next close of 10 yuan, fee 0.495 yuan; cash is 9.505 yuan. At a later price of 10.20 yuan, shares plus cash are 1,019.305 yuan, a +1.9305% net return. | Show the order, fill, fee, cash and valuation; the account has not sold, so no exit fee is included. |
| Benchmark | A separately specified, synthetic benchmark earns +3% over the same entry-to-valuation interval. | Net return is positive but trails the benchmark by 1.0695 percentage points; that is not outperformance. |

If only the +1.9305% headline is available, account evidence is insufficient:
request the initial cash, positions, orders and fills with timestamps and prices,
fees, cash movements and valuation, together with a comparable benchmark and
interval. Mark missing items unknown; do not reconstruct a fill, claim
reconciliation, or infer benchmark outperformance. If an input or step fails,
keep the original learning goal and progress note and retry that step when its
blocker is resolved.

### Run the three layers with Copilot

The first two entries use synthetic teaching inputs. The third requires
a completed Mini batch. The benchmark is a separate comparison. Use a fresh output
directory and keep the layers separate. [The evaluation guide](evaluation.md)
defines every column and validation rule.

- **Factor (layer 1)** — `factor.csv` with
  `timestamp,symbol,score,forward_return` rows
  `2025-01-02,510050,0.10,0.02` and `2025-01-02,510300,0.05,0.03`:
  `joseph-copilot evaluate factor.csv --target factor --mode cross_sectional --output ./lesson-factor`
  reports one period with `rank_ic = -1`, matching the table row; it is a
  sample diagnostic, not an account return.

- **Ideal portfolio (layer 2)** — Python API only. Start the holding
  interval at the assumed entry close on January 3, after the January 2 review.
  The next mark is January 6. This gives `total = 0.02` (+2%) before costs.

  ```python
  import pandas as pd
  from joseph_copilot.strategy import evaluate_portfolio

  dates = pd.to_datetime(["2025-01-03", "2025-01-06"])
  weights = pd.DataFrame({"510050": [1, 0], "510300": [0, 0]}, index=dates)
  returns = pd.DataFrame({"510050": [None, .02], "510300": [None, .03]}, index=dates)
  print(evaluate_portfolio(weights, returns).metrics)
  ```

- **Funded account (layer 3)** — the 99-share fill above is a synthetic
  assumption. Actual lot constraints may prevent the order. Evaluate a completed
  Mini batch result directory with
  `joseph-copilot evaluate ./batch --target mini --output ./lesson-account`;
  report its interval, return, drawdown and booked fees, and note that fills
  and costs come from simulation. Without a Mini batch result, keep this layer
  unverified instead of inferring it from the ideal portfolio.

## Run the five notebooks

For a first lesson pause after each notebook and ask the learner to explain the
same decision and the next question. For a fast replay summarize all five using
the same rebalance, pausing only for unresolved decisions. In either mode show
factor, ideal portfolio and funded account separately; do not turn an omitted
or unavailable account table into a successful result.

For an actual notebook run, follow the selected guide's inputs and environments,
restart each kernel and Run All. Link the local notebook, read its outputs directly,
point out a chart or table, explain a limitation and offer the next decision.
Do not write substitute scoring code. The synthetic illustration above is separate:
never prefill the real 01/02 selection with 510050 or its fabricated numbers.
Pick one actual review decision from this run's 01 output, record its date,
eligible funds, scores, selection and evidence, then trace that same decision
through 02–04 only where this run's outputs support it. If a row, fill or
comparison is absent, mark it unverified and retain the blocker; do not infer it.

1. **Strategy idea (01)** — Read the actual first decision and its information
   cutoff from the current 01 output; ask when the order can fill. The real
   notebook requires local historical inputs; stop if they are missing.
2. **Independent replication (02)** — Locate that same actual decision in the
   current 02 output and trace its next-close fill, factor, ideal return, fee,
   shares, cash and account value where shown. Use the independent environment.
   Record unavailable details as unverified instead of importing synthetic values.
3. **DAL comparison (03)** — Trace the same actual decision through the two
   input routes where available. Compare symbols, sessions, gaps, raw prices and
   total-return levels before signals or NAV. Show the earliest mismatch and its
   effect; stop on an unresolved conflict, check mappings and revisions, and never
   shorten the window.
4. **Joseph Mini (04)** — Explain factor ranking, ideal weights and funded
   account separately. Compare actual signals, holdings, fills, dividends, cash,
   fees and daily NAV only where evidence permits. Batch independently calculates
   decisions; do not assume equality to teaching targets. Explain benchmark,
   annualization and Copilot comparison when supported.
5. **Joseph Batch (05)** — Follow the selected market guide's Batch replay
   setup. For China, inspect `batch.yaml`, then rerun the installed Batch from a
   clean kernel. For GEM, follow its in-memory Batch notebook and data-rights
   instructions; its CLI rejects this configuration because it requires an
   output directory. Do not switch markets to work around that restriction.
   Interpret only its funded accounts, including a comparable benchmark and
   drawdown when the run provides them. Do not claim that a particular decision
   or fill was reproduced without per-decision evidence. No efficacy claims.

For China, use the same period and valuation convention for the funded strategy
and `Equal_weight`; compare both total returns and maximum drawdowns, and mark
missing or noncomparable evidence unverified. Maximum drawdown measures the
largest fall from a previous NAV peak, and requires the path, not one endpoint.
In the frozen guide's historical 05 notebook, cell `35340fb5` displays
`report.net`, `report.summary` and `report.annual_returns`: `report.summary`
contains the `Equal_weight` and strategy columns, including `Total return (%)`
and `Max drawdown (%)`. Cell `9d5fd4b8` calls `report.plot(...)`; its lower
panel is the drawdown view. The China guide states that 05's drawdown panel
focuses on the three strategies, so do not assume the benchmark drawdown line
is present there; use the summary table for its value. If the table or figure
is unavailable in the current run, mark the relevant comparison unverified.

Those saved 04–05 outputs are historical, attributed by Pilot to revision
`5c6bd5d`, and do not prove the current revision was run. Label saved outputs
as historical and distinguish them from freshly produced output, including
its code and input revision. Do not carry the historical numbers into a new run.

Invite the learner to copy the walkthrough's example, choose a parameter
variation the current guide supports (for example a shorter lookback) and
rerun. Label it exploratory and preserve the baseline. Ask them to explain one
trade and one difference in their own words. Offer the guide's next supported
example, keeping its teaching-window rules distinct from lookback parameters.

Record explicit invocation, natural-language discovery and human trials
separately in local notes. For each record elapsed time, help, extra searches,
sanitized commands and errors, output paths and what the learner explained.
Mark unobserved items unknown. A CLI run alone verifies neither discovery nor
understanding.
