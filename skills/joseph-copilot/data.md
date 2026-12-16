# Optional cached market data

If the user has the optional `joseph-dal` extra installed, use the `joseph-dal`
CLI for cached market-data queries (`joseph-dal daily --list` first). Its core
commands need a separately installed data provider and a prepared cache; if
either is missing, explain the limitation and do not substitute online data,
raw files or the demo. Never print credential values.

## If a learner requests Tiingo

First check the right to use the provider and the account's permitted uses.
The Copilot DAL extra installs the host only. The [plugin metadata](https://github.com/hanzhichao2000/joseph-dal/blob/bba8aaaa347a1b9c3ee5d8a88629fd063060a9b8/providers/tiingo/pyproject.toml)
lists a proprietary license pending a decision. Do not assume installation or
redistribution rights. If unresolved, stop this route and offer the learner
an explicit choice of a synthetic run. Do not switch sources automatically.

For an authorized installation, point the learner to [Tiingo's instructions](https://www.tiingo.com/kb/article/where-to-find-your-tiingo-api-token/)
and [their token page](https://api.tiingo.com/account/api/token). This is a
vendor credential. No separate universal DAL token is required. Have the
learner set `JOSEPH_TIINGO_TOKEN` privately in their local environment using
a secret manager, then restart the process inheriting it. The [provider example](https://github.com/hanzhichao2000/joseph-dal/tree/bba8aaaa347a1b9c3ee5d8a88629fd063060a9b8/providers/tiingo)
explicitly reads `TIINGO_TOKEN` instead. Never ask for the value in chat or
place it in commands, notebooks, logs, receipts or Git. Report only configured
or absent and whether authorization was verified. Presence alone proves no access.
At that revision discovery can fail for all providers if one installed plugin
lacks credentials. Keep that plugin in a separate environment.

Only after explicit authorization, test one permitted symbol and session.
On denial check entitlement, on rate limits pause until the permitted retry,
and on missing or conflicting bars verify mapping, calendar, time zone and
revision before proceeding. Require the full universe, warm-up, execution tail,
point-in-time availability and corporate actions. The pinned daily provider
can return missing adjusted closes and does not expose cash dividend and split
events. Verify those separately or stop the cash replay. Fill on raw prices. Use total
returns for ranking and credit dividends only once in the cash account.

Without retention rights use only permitted in-memory instruction outside
autosaving notebooks, caches and reports. Historical Pilot replay requires
fixed authorized revisions. If unavailable, stop there. A transient response
cannot establish a reproducible historical run.
