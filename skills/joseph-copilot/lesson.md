# Teach an ETF replication

Ask once, in the learner's language, whether to teach from scratch, replay
quickly, or demonstrate without an account. Reuse choices already given.
For a fast replay summarize each stage and pause only for unresolved decisions.
For a first lesson pause after each notebook. For a no-account demo use only
synthetic inputs and skip credential setup.

## Prepare a workspace

1. Explain the next commands. In a new research directory reuse an isolated
   Python 3.11+ environment or create one with `python3 -m venv .venv` and
   `. .venv/bin/activate` on Linux or macOS. Install Copilot as in SKILL.md
   if missing. Run doctor and the offline demo there. Time the first readable
   report and explain what the synthetic rows represent.
2. Follow [Pilot's environment and notebook instructions](https://github.com/hanzhichao2000/joseph-pilot/blob/main/notebooks/dual-momentum/README.md).
   Work on a local copy of the whole guide with its modules and source notes.
   Use the specified interpreter for each stage. Do not mix dependency pins
   or install Joseph into the independent environment. If a module is missing,
   check the kernel's `sys.executable`, restore the guide's environment and
   restart that kernel. Stop at a missing public dependency.
3. Start with the walkthrough's supported first example. Keep a local progress note with strategy, code version,
   data mode and permitted revision, symbols, dates, costs, parameters, last
   successful notebook and next decision. Resume from those files after a
   stop. Recheck affected stages if inputs change. Never overwrite a learner's
   prior run or store restricted outputs.

## Run the lesson

Restart each kernel and Run All. For every step link the local notebook,
point out a chart or table, explain one limitation and offer the next decision.
Read the notebook outputs directly. Do not write substitute scoring code.

1. **Strategy idea** — Walk through one dated choice by hand.
   For example, if SPY, ACWX and BIL gain 8%, 10% and 2% over 12 months, SPY passes
   the hurdle and ACWX wins. Ask when the trade can execute. Agree on
   symbols, interval and parameters within the supported example. For real
   inputs consult [data access](data.md) before doing anything online.
2. **Independent replication** — Show a signal, its next-session
   fill, the fee and resulting cash. Use only the independent environment.
3. **DAL comparison** — Compare symbols, sessions, gaps, raw prices
   and total-return levels before comparing signals or NAV. For a mismatch
   show the earliest affected row and trace its effect. Stop on an unresolved
   conflict and check mappings and revisions. Never shorten the window.
4. **Full reconciliation** — Check signals, target holdings, fills, dividends,
   cash, fees and daily NAV against the stated tolerances. Explain the
   benchmark, annualization and Copilot comparison. If rows match, say so.
   Use a cost scenario to illustrate a real difference. No efficacy claims.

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
