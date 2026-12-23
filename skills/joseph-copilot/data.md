# Optional cached market data

If the user has the optional `joseph-dal` extra installed, use the `joseph-dal`
CLI for cached market-data queries; check the installed CLI's help for current
subcommands and their options. Its core commands need a separately installed
provider and a prepared cache. If either is missing, explain the limitation and
ask before offering a synthetic run. Do not substitute sources automatically.
The free evaluation path requires no private repository installation.

Before using a provider, verify the user's authorization, permitted uses,
retention rights, and data coverage. Keep credentials private: never ask for or
print their values, or place them in commands, notebooks, logs, receipts or Git.

For historical replay, verify the data covers the requested period, point-in-time
availability, and relevant corporate actions. Use authorized, reproducible data
revisions; if the required rights or coverage cannot be established, stop the
historical route.
