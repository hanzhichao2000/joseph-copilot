# Optional cached market data

If the user has the optional `joseph-dal` extra installed, use the `joseph-dal`
CLI for cached market-data queries; check the installed CLI's help for current
subcommands and their options. Its core commands need a separately installed
data provider and a prepared cache; if either is missing, explain the
limitation and do not substitute online data, raw files or the demo. Never
print credential values.

## If a learner requests Tiingo

First check the right to use the provider and the account's permitted uses.
The Copilot DAL extra installs the host only. Consult the installed DAL and
provider versions' own documentation and metadata for installation and
redistribution rights, credential variable names, discovery behavior, adjusted
prices and corporate-action coverage; these can change between revisions. If
rights or required coverage cannot be verified, stop this route and offer the
learner an explicit choice of a synthetic run. Do not switch sources
automatically.

For an authorized installation, point the learner to [Tiingo's instructions](https://www.tiingo.com/kb/article/where-to-find-your-tiingo-api-token/)
and [their token page](https://api.tiingo.com/account/api/token). This is a
vendor credential; no separate universal DAL token is required. Have the
learner set the token variable named by the installed provider's documentation
privately in their local environment using a secret manager, then restart the
process inheriting it. Never ask for the value in chat or place it in commands,
notebooks, logs, receipts or Git. Report only configured or absent and whether
authorization was verified. Presence alone proves no access. If provider
discovery fails, check whether one installed plugin lacks credentials and keep
that plugin in a separate environment.

Only after explicit authorization, test one permitted symbol and session.
On denial check entitlement, on rate limits pause until the permitted retry,
and on missing or conflicting bars verify mapping, calendar, time zone and
revision before proceeding. Require the full universe, warm-up, execution tail,
point-in-time availability and corporate actions. Verify adjusted closes, cash
dividend and split coverage for the installed provider before a cash replay.
Fill on raw prices. Use total returns for ranking and credit dividends only
once in the cash account. If the required coverage is unavailable, stop the
cash replay.

Without retention rights use only permitted in-memory instruction outside
autosaving notebooks, caches and reports. Historical Pilot replay requires
fixed authorized revisions. If unavailable, stop there. A transient response
cannot establish a reproducible historical run.
