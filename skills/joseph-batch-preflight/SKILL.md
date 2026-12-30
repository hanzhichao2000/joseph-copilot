---
name: joseph-batch-preflight
description: Configure Joseph Mini Batch YAML and DAL sources, diagnose Lake pins or missing inputs, and run --prepare-only before backtesting. Use for 策略开发完成、回测前真实数据预检、固定合约、动态主力、股票或 ETF 数据需求、名册和执行条款缺口.
---

# Prepare a Mini batch

After strategy development, validate the **real** inputs before starting a
backtest. First identify the strategy version, market, instruments, dates,
warm-up, decision and execution clocks, and authorized sources. Preparation
can fetch data and write caches. Respect access limits and keep credentials
out of YAML, logs and reports. If only a fixture is available, report the
real-data check as blocked. For existing results use the
[Copilot evaluation guide](../joseph-copilot/evaluation.md).

Use a Copilot revision containing this Skill. These examples target
[Mini v0.6.11](https://github.com/hanzhichao2000/joseph-mini/tree/d51de9b4b5844528472ba8f9540e7f87d9899215)
and [DAL v0.4.10](https://github.com/hanzhichao2000/joseph-dal/tree/56d1c33d1999829338e1a5784f45e43d756a4989).
Use the recorded environment on a supported producer platform. Check
`joseph-copilot doctor` → `platform_capabilities.batch_generation`.
Verify the Mini entry point in that environment before executing any batch.

```sh
python -c 'import importlib.metadata as m; print(*(m.version(p) for p in ("joseph-mini","joseph-dal"))); print([e.value for e in m.entry_points(group="console_scripts", name="joseph")])'
command -v joseph
joseph batch --help
```

Expect `0.6.11 0.4.10`, one `joseph_mini.batch_cli:main` and the
environment's own executable with `--prepare-only`. Resolve any mismatch
before continuing. The optional Lake reader below is separate.

## Minimal offline check

Use the public [batch-fixture directory](https://github.com/hanzhichao2000/joseph-mini/tree/d51de9b4b5844528472ba8f9540e7f87d9899215/examples/batch-fixture)
from that exact Mini checkout. Set `MINI_FIXTURE` to its absolute directory.
Run in a new empty directory with the environment activated. This single
instance uses a synthetic marker and local rows. Its custom `example-bars`
and same-close fills are only for testing the wiring.

```sh
(
set -eu
export PYTHONPATH="${MINI_FIXTURE:?Set MINI_FIXTURE to the public fixture directory}"
export JOSEPH_BATCH_FIXTURE_DATA="$MINI_FIXTURE/rows.json"
export XDG_CONFIG_HOME="$PWD/config"
mkdir -p "$XDG_CONFIG_HOME/joseph"
(umask 077 && printf 'JOSEPH_FIXTURE_MARKER=local-sample\n' > "$XDG_CONFIG_HOME/joseph/.env")
cat > batch.yaml <<'YAML'
plugins: [batch_fixture]
start: '2025-01-02'
end: '2025-01-03'
portfolios:
  - {id: equal, klass: EqualNotional}
accounts:
  - {id: main, initial_capital: 200000}
strategies:
  - id: sample
    portfolio: equal
    accounts: [main]
    klass: FixtureStrategy
    params: {quantity: 1}
trading_gateway:
  klass: NaiveBarGateway
  params: {fill_timing: same_close}
dal:
  cache_dir: cache
  sources:
    example-bars: [fixture]
    future-contract-catalog: [fixture-catalog]
    execution-terms: [fixture-terms]
    trading-calendar: [fixture]
YAML
JOSEPH_BATCH_FIXTURE_CALLS="$PWD/cold.calls" joseph batch --path-config batch.yaml --prepare-only > prepared.json
python -c 'import json; r=json.load(open("prepared.json")); print(r["status"], r["window"]); raise SystemExit(r["status"] != "prepared" or bool(r["deferred"]))'
JOSEPH_BATCH_FIXTURE_CALLS="$PWD/warm.calls" joseph batch --path-config batch.yaml --dir-output synthetic
test ! -e warm.calls
)
```

Expect `prepared`, a cold call log and a separate synthetic replay without
another fixture fetch. Do not reuse this directory as real-data evidence.

## Build the real YAML

1. Replace `plugins` with trusted importable modules registering the strategy
   (`STRATEGIES`) and selected providers (`DAL_PROVIDERS`). Match each
   `klass` to its registration and `params` to its constructor. Keep unique
   IDs and bind each strategy to one portfolio and one existing account via
   `accounts: [main]`. Choose capital, lot constraints, gateway timing and
   fees for the intended account. Defaults include `execution: immediate`
   and `order_owner: mini-reference`.
2. Set inclusive `start` and `end`. CLI `--start` and `--end` override
   together. Record effective dates and keep both runs identical. Plan extra
   sessions for lookback, selection, settlement and any expiry filter.
3. Inventory strategy demands and Mini's additional requirements separately.
   For each capability record the requested day, subject (product or physical
   symbol), interval, fields, units, cutoff and provider. Compare exact
   coverage cells against delivered rows and their revisions. A date range
   alone can hide missing contracts or sessions.
4. Choose sources and pin the data as below. Save the YAML in a fresh work
   directory. Keep cache, results and Lake source directories separate.

### Demand examples

These are alternative fragments for matching strategy plugins. Use symbols
from the authorized catalog. The fixture above has its own demand contract.

**Fixed futures.** For a strategy accepting a physical instrument, use
`params: {primary_instrument: CFFEX.IF2502}` inside its strategy entry.
For a daily session request `CoverageCell("future-bar", day, "CFFEX.IF2502")`
from `joseph_dal`. Verify the product catalog, listing dates, multiplier,
physical bars and `execution-terms` for that contract, date and account
category, including both margin directions and applicable fees. Add
`future-bar-minute` at the required interval for intraday execution. Separate
product-level catalog keys from physical execution keys. Investigate any
unexpected expansion before widening the request.

**Dynamic futures.** For a weight strategy supporting Universe injection,
add this top-level selection by open interest. Omit duplicate instrument and
product parameters from the strategy.

```yaml
universe:
  symbols: [{symbol: "CFFEX.IF%1"}]
  filters:
    futures: {min_volume: 0}
```

Plan `trading-calendar` first, including warm-up and the preceding trading
session. At each selection cutoff use the previous session's
`future-contract-catalog` and physical `future-bar` rows with visible
`open_interest` and `volume`. Check `observation-admission` when Mini
must resolve the selector. Verify daily selections, rollovers and execution
inputs for selected and carried contracts. A normal empty selection can
leave exposure flat. A data error blocks replay. Declare extra physical
coverage for holdings or open orders with strategy-level
`prepare_coverage: [CFFEX.IF2502]`. This does not create positions.

**Stock data only.** Example daily request for a consumer that needs a stock
close, using its provider's canonical symbol and trading sessions:

```python
from joseph_dal import CoverageCell
cells = [CoverageCell("spot-bar", day, "SSE.600000") for day in sessions]
```

Check listing, suspension, corporate actions, price adjustment, currency and
the time the close became visible. This Mini daily weight execution path
requires ETF targets. Stop at data verification for stocks. Never relabel a
stock to pass admission.

**ETF.** For a calendar strategy with `instrument_kind = "etf"`,
`clock = "spot-bar"` and `decision_timing = "next_close"`, use a separate
whole-share account, EqualNotional and a daily provider implementing
`validate_daily_universe`. Example with explicit synthetic zero fees:

```yaml
universe: [{symbol: NYSE_ARCA.SPY, name: Sample ETF}]
trading_gateway:
  klass: NaiveBarGateway
  params: {fill_timing: next_close, participation: 1.0, commission_bp: 0}
```

Request `spot-bar` for every member and every warm-up and replay session.
Check explicit `asset_type: ETF`, common close times and visibility by
close. Use a verified commission rate or configure `execution-costs`.
Manifest mode also needs `trading-calendar`, `security-status` for listing
and tradability, and `corporate-action` for distributions and conversions.
Confirm registrations for all roles before choosing this mode.

### Connect DAL and Lake

`dal.sources` maps capability IDs to ordered provider IDs. `dal.providers`
passes settings keyed by selected provider ID. Inspect the actual plugin
registrations and supported schemas first. For automatic discovery of data
use a writable file `dal.cache_dir` relative to the YAML. For fixed replay
use a trusted bundle. Example of **one role** to merge into a full setup,
assuming the matching optional `joseph-dal-lake` 0.1.8 reader is available.
Replace paths and both digest placeholders before parsing. Include the
strategy module alongside the reader.

```yaml
plugins: [my_strategy, joseph_dal_lake]
dal:
  sources:
    future-bar: [lake_future_bar]
  providers:
    lake_future_bar:
      root: /data/snapshots/future-bar
      pin: "<trusted snapshot digest>"
  manifest:
    path: inputs/bundle.json
    sha256: "<trusted bundle digest>"
```

- Use the absolute leaf directory containing the snapshot objects as factory
  `root`. Supply its immutable snapshot digest as `pin` (64 lowercase hex
  characters). Do this separately for each selected Lake reader. Other
  registrations include `lake_future_contract_catalog`, `lake_execution_terms`,
  `lake_future_bar_minute`, `lake_spot_bar` and `lake_trading_calendar`.
  This reader has no corporate-action or security-status registration.
- `manifest.path` resolves from the YAML directory. Its independent
  `sha256` authenticates the entire bundle file. Obtain both digests from
  trusted publication evidence. Never silently follow a changed `CURRENT`.
  The version 1 JSON bundle has a `roles` map by capability with exactly one
  configured source per role. A snapshot role contains `root`, `pin` and
  nonempty `scope`. Match the provider leaf and digest. Relative role roots
  resolve from the bundle directory. Scope entries contain `capability_id`,
  `day`, `symbol` and, for minute data, `interval`. Cover the full planned
  demand including warm-up. A receipt role uses `revisions` instead.
- Omit `cache_dir` for this fixed example. Do not combine `dal.manifest`
  with `dal.revisions`, `dal.expected_records`, `dal.replay_manifests` or
  legacy corporate actions. Remove retired `dal.lake_snapshots`. A
  preparation report or Mini output manifest cannot serve as the input bundle.

## Real-data gate

Run in the producer environment with a fresh report path. Keep stderr
separate and inspect diagnostics locally. Preparation may populate the DAL
cache. It runs no trading decisions or orders and publishes no batch result.

```sh
joseph batch --path-config real.yaml --prepare-only > preflight.json
```

1. Require exit 0 and one JSON object with `status: prepared`. Inspect
   `window`, `read_policy`, ordered `stages`, and `capabilities` with
   status, cells and revisions. Confirm all required stages completed.
   Explain each skipped stage and each `deferred` reason and count. Stop
   on required or unexplained deferrals, `partial`, `failed`, `unresolved`,
   nonzero exit or missing JSON. Usage and early configuration failures can
   produce only stderr. Never combine `--prepare-only` with `--dir-output`.
2. Independently check real source identity, pins, exact coverage, fields,
   units and semantics against strategy and framework requirements. Verify
   `known_at` and any `field_known_at` against decision, execution and
   settlement cutoffs, including time zones. A bar timestamp alone cannot
   prove availability. Treat `pit_availability` as a summary. Reject late
   inputs and missing required fields even when the schema allows omission.
3. Record versions, config hash, demands, revisions, counter evidence,
   discrepancies and the owner's acceptance decision separately from
   `prepared`. Compare a bounded sample to trusted reference values. For a
   changed acquisition path verify parity and call limits before scaling.
   Claim zero upstream calls only with complete observations for every
   relevant provider (`source_counters.measured: true`, `attempts: 0`,
   `live_client_constructions: 0`). Missing counters leave calls unknown.

Only after real-input acceptance and authorization for replay, start a new
process with the same configuration, data versions and cache and a fresh
output directory. Verify warm reuse, compare revisions and check results
against the reference before drawing conclusions. Recheck changed inputs.

```sh
joseph batch --path-config real.yaml --dir-output replay
```

## Route failures

| Symptom | Owner and next check |
|---|---|
| Unknown class, invalid binding, missing source | Strategy owner checks modules, IDs, account list, timing and declared demands. |
| Unregistered provider, unsupported field or schema, uncached provider | DAL/plugin owner checks registrations, mappings, file cache support and field availability. Preparation refuses memory-only or cache-disabled providers. |
| Digest mismatch, missing partition or scope gap | Lake publisher verifies leaf, version and coverage, then supplies a verified publication. Consumer checks bundle scope and independently supplied hashes. |
| Wrong physical key, extra product request or unexpected cutoff | Compare strategy cells with framework-added cells. Give Mini the smallest sanitized config, stage and expected versus actual keys if planning diverges. |
| Missing calendar, roster, costs or late terms | Identify the first missing day, symbol, field and cutoff. Check strategy timing, DAL semantics and Lake coverage in order. Preserve the failure and repeat preflight after correction. |

Report verified market coverage separately from execution readiness. Do not
fill gaps with synthetic rows, shift clocks or disable checks to force a run.
