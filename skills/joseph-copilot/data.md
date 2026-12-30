# From real observations to a first report

For a first ETF lesson, start with [四宽基趋势轮动](SKILL.md#four-etf-rotation)
even without data. Use only the user's designated, authorized and trusted
workspace README for its rules, preflight and replay commands. With a complete
Mini result, skip generation and go straight to [account evidence](evaluation.md#account-evidence).

For a standalone Mini Batch YAML, follow [Batch configuration and DAL preflight](../joseph-batch-preflight/SKILL.md) after strategy development. Verify real data before replay.

1. For a matching predictions and outcomes pair, use the [paired evaluation
   instructions](evaluation.md). Confirm source, dates, horizon and return
   definition first. No provider is required to evaluate local files.
2. For an existing supported Mini batch, use `--target mini` on its result
   directory. Keep account evidence separate from signal diagnostics.
3. With daily observations alone, identify the example that generated the
   forecast, its warm-up, the decision clock and how outcomes are defined.
   Reuse its documented preparation step. Never treat a price column as a
   return, make up observations or write a substitute evaluator.
4. With no data, explain the input needed for the requested task. The package
   includes no historical feed. For ETF learning, start with the
   [conceptual lesson](SKILL.md#four-etf-rotation) and list gaps. Use the
   [course setup](lesson.md) only for an explicit course request.
   A synthetic installation check requires a separate explicit request.

For a first paired report, show the evaluated interval, observations retained
per model, excluded rows, valid months, Rank IC and group returns from the saved
tables. Report unavailable values explicitly. If timestamps are missing, describe
the result as retrospective. Never infer fills or net account returns.
Record the input hashes and version so the user can repeat the same evaluation.

## Optional cached market data

If the user has the optional `joseph-dal` extra installed, use the `joseph-dal`
CLI for cached market-data queries; check the installed CLI's help for current
subcommands and their options. Its core commands need a separately installed
provider and a prepared cache. If either is missing, explain the limitation and
identify the missing prerequisite. Do not substitute sources automatically.
The free evaluation path requires no private repository installation.

Before using a provider, verify the user's authorization, permitted uses,
retention rights, and data coverage. Keep credentials private: never ask for or
print their values, or place them in commands, notebooks, logs, receipts or Git.

For historical replay, verify the data covers the requested period, point-in-time
availability, and relevant corporate actions. Use authorized, reproducible data
revisions; if the required rights or coverage cannot be established, stop the
historical route.
