from types import SimpleNamespace

import pytest


import numpy as np
import pandas as pd
import pyarrow as pa

from joseph_copilot import strategy


def test_first_cost_and_cross_year_returns():
    dates = pd.to_datetime(["2020-12-31", "2021-01-04", "2021-01-05", "2021-01-06"])
    nav = pd.Series([0.9, 0.99, 1.1, 1.05], index=dates)
    result = strategy.evaluate_nav(nav, years=5)
    row = result.metrics.iloc[0]
    returns = np.array([-0.1, 0.1, 1.1 / 0.99 - 1, 1.05 / 1.1 - 1])
    assert row.total == pytest.approx(0.05)
    assert row.cagr == pytest.approx(1.05**0.2 - 1)
    assert row.max_drawdown == pytest.approx(-0.1)
    assert row.max_drawdown_days == 2
    assert row.calmar == pytest.approx(row.cagr / 0.1)
    assert row.vol == pytest.approx(returns.std(ddof=1) * np.sqrt(252))
    assert row.sharpe == pytest.approx(returns.mean() * 252 / row.vol)
    downside = np.sqrt(np.mean(np.minimum(returns, 0) ** 2))
    assert row.sortino == pytest.approx(returns.mean() * np.sqrt(252) / downside)
    assert pd.isna(row.fees_booked)
    assert result.annual.year.tolist() == [2020, 2021]
    np.testing.assert_allclose(result.annual.total, [-0.1, 1.05 / 0.9 - 1])
    np.testing.assert_allclose(result.curves.nav, nav)


def test_flat_and_unrecovered():
    dates = pd.date_range("2020-01-01", periods=3)
    row = strategy.evaluate_nav(pd.Series(1.0, index=dates)).metrics.iloc[0]
    assert row.years == pytest.approx(3 / 365.2425)
    assert row[["sharpe", "sortino", "calmar"]].isna().all()
    assert row.max_drawdown_days == 0
    loss = strategy.evaluate_nav(pd.Series([1.0, 0.9, 0.95], index=dates))
    assert loss.metrics.max_drawdown_days.item() == 2


@pytest.mark.parametrize(
    "values,dates",
    [
        ([], []),
        ([0], [1]),
        ([np.nan], [1]),
        ([np.inf], [1]),
        ([1, 1], [1, 1]),
        ([1, 1], [2, 1]),
    ],
)
def test_invalid_nav(values, dates):
    with pytest.raises(ValueError):
        strategy.evaluate_nav(pd.Series(values, index=pd.to_datetime(dates, unit="D")))


@pytest.fixture
def batch(monkeypatch):
    dates = pd.date_range("2020-01-01", periods=2).date.tolist()

    def instance(capital, terminal):
        return SimpleNamespace(
            summary={"terminal_equity": terminal, "fill_count": 1, "total_fees": 1.0},
            tables={
                "daily": pa.table(
                    {
                        "trading_date": dates,
                        "equity": [capital - 1, terminal],
                        "fees": [1.0, 0.0],
                        "fill_count": [1, 0],
                    }
                ),
                "fills": pa.table(
                    {"trading_date": dates[:1], "fee": [1.0], "fill_quantity": [1.0],
                     "symbol": ["X"], "fill_id": ["f1"]}
                ),
                "ledger": pa.table(
                    {
                        "entry_type": ["INIT", "COMMISSION", "SETTLEMENT"],
                        "amount": [capital, -1, terminal - capital + 1],
                        "trading_date": [dates[0], *dates],
                        "symbol": [None, "X", "X"],
                        "source_id": [None, "f1", None],
                        "balance_after": [capital, capital - 1, terminal],
                    }
                ),
            },
        )

    data = SimpleNamespace(
        run={"configuration": {"accounts": [{"initial_capital": 400}]}},
        instances={"A": instance(100, 110), "B": instance(300, 298)},
    )
    monkeypatch.setattr("joseph_mini.batch_results.read_results", lambda path: data)
    return data


def test_portfolio_uses_capital_and_adds_back_only_verified_fees(batch):
    report = strategy.evaluate_strategy("batch")
    assert len(report.metrics) == 6
    portfolio = report.metrics.query("name == 'Portfolio'").set_index("mode")
    assert portfolio.loc["as_booked", "total"] == pytest.approx(0.02)
    assert portfolio.loc["as_booked", "fees_booked"] == 2
    assert portfolio.loc["as_booked", "fills"] == 2
    gross = report.curves.query("name == 'Portfolio' and mode == 'add_back_fees'")
    np.testing.assert_allclose(gross.nav, [1, 1.025])


def test_inconsistent_fees_and_transfers_rejected(batch):
    tables = batch.instances["A"].tables
    tables["fills"] = tables["fills"].set_column(1, "fee", [[2.0]])
    with pytest.raises(ValueError, match="fees"):
        strategy.evaluate_strategy("batch")
    tables["fills"] = tables["fills"].set_column(1, "fee", [[1.0]])
    _transfer(batch.instances["A"], 1, 0)
    with pytest.raises(ValueError, match="transfer"):
        strategy.evaluate_strategy("batch")


def _transfer(instance, amount, day):
    tables = instance.tables
    ledger = tables["ledger"]
    daily = tables["daily"].to_pandas()
    frame = ledger.to_pandas()
    frame.loc[len(frame)] = {
        "entry_type": "PORTFOLIO_TRANSFER", "amount": amount, "trading_date": daily.trading_date[day]
    }
    frame = frame.sort_values("trading_date", kind="stable")
    frame["balance_after"] = frame.amount.cumsum()
    tables["ledger"] = pa.Table.from_pandas(frame, schema=ledger.schema, preserve_index=False)
    daily.loc[day:, "equity"] += amount
    instance.summary["terminal_equity"] += amount
    tables["daily"] = pa.Table.from_pandas(daily, preserve_index=False)


def test_internal_transfers_only_keep_portfolio(batch):
    _transfer(batch.instances["A"], -10, 1)
    _transfer(batch.instances["B"], 10, 1)
    report = strategy.evaluate_strategy("batch")
    assert report.excluded_instances == ("A", "B")
    assert set(report.metrics.name) == {"Portfolio"}
    assert report.metrics.iloc[0].total == pytest.approx(0.02)


def test_transfers_must_balance_each_day(batch):
    _transfer(batch.instances["A"], -10, 0)
    _transfer(batch.instances["B"], 10, 1)
    with pytest.raises(ValueError, match="transfer"):
        strategy.evaluate_strategy("batch")


def test_account_capital_must_reconcile(batch):
    batch.run["configuration"]["accounts"][0]["initial_capital"] = 399
    with pytest.raises(ValueError, match="capital"):
        strategy.evaluate_strategy("batch")


@pytest.mark.parametrize("nested", [False, True])
def test_account_formats_produce_identical_results(batch, nested):
    expected = strategy.evaluate_strategy("batch")
    if nested:
        config = batch.run["configuration"]
        config["portfolio"] = {"accounts": config.pop("accounts")}
    actual = strategy.evaluate_strategy("batch")
    for field in ("metrics", "annual", "curves"):
        pd.testing.assert_frame_equal(getattr(actual, field), getattr(expected, field))
    assert actual.excluded_instances == expected.excluded_instances
    assert actual.fractional_fills == expected.fractional_fills


@pytest.mark.parametrize("top,nested", [(400, 399), (399, 400), (400, 400)])
def test_dual_account_representations_rejected(batch, top, nested):
    batch.run["configuration"] = {
        "accounts": [{"initial_capital": top}],
        "portfolio": {"accounts": [{"initial_capital": nested}]},
    }
    with pytest.raises(ValueError, match="ambiguous"):
        strategy.evaluate_strategy("batch")


@pytest.mark.parametrize("run", [
    {}, {"configuration": None}, {"configuration": {}},
    {"configuration": {"portfolio": {}}}, {"configuration": {"portfolio": None}},
    {"configuration": {"accounts": None}}, {"configuration": {"accounts": {}}},
    {"configuration": {"accounts": "bad"}}, {"configuration": {"accounts": [None]}},
    {"configuration": {"accounts": [{}]}},
    {"configuration": {"accounts": [{"initial_capital": "bad"}]}},
])
def test_malformed_run_configuration_rejected(batch, run):
    batch.run = run
    with pytest.raises(ValueError):
        strategy.evaluate_strategy("batch")


@pytest.mark.parametrize("nested", [False, True])
def test_missing_capital_rejected_for_each_format(batch, nested):
    accounts = [{}]
    batch.run["configuration"] = {"portfolio": {"accounts": accounts}} if nested else {"accounts": accounts}
    with pytest.raises(ValueError, match="capital"):
        strategy.evaluate_strategy("batch")


@pytest.mark.parametrize("accounts", [[], [{"initial_capital": 200}, {"initial_capital": 200}]])
def test_requires_single_account(batch, accounts):
    batch.run["configuration"]["accounts"] = accounts
    with pytest.raises(ValueError, match="single account"):
        strategy.evaluate_strategy("batch")


def test_constant_growth_has_no_sharpe():
    nav = pd.Series(1.01 ** np.arange(1, 11), index=pd.date_range("2020-01-01", periods=10))
    result = strategy.evaluate_nav(nav)
    assert pd.isna(result.metrics.sharpe.item())
    assert result.fractional_fills is None


def test_ledger_commission_must_match_by_day(batch):
    tables = batch.instances["A"].tables
    tables["ledger"] = tables["ledger"].set_column(
        2, "trading_date", [[pd.Timestamp("2020-01-01").date()] + [pd.Timestamp("2020-01-02").date()] * 2]
    )
    with pytest.raises(ValueError, match="COMMISSION"):
        strategy.evaluate_strategy("batch")


def test_total_fees_must_match(batch):
    batch.instances["A"].summary["total_fees"] = 2.0
    with pytest.raises(ValueError, match="total_fees"):
        strategy.evaluate_strategy("batch")


def test_fractional_fill_count(batch):
    for key, q in [("A", 1.5), ("B", 1.0 + 1e-10)]:
        tables = batch.instances[key].tables
        tables["fills"] = tables["fills"].set_column(2, "fill_quantity", [[q]])
    assert strategy.evaluate_strategy("batch").fractional_fills == 1


def test_v1_results_are_unsupported(batch):
    batch.run = None
    with pytest.raises(ValueError, match="v1"):
        strategy.evaluate_strategy("batch")


def test_two_symbols_same_day_fees_must_match_each_contract(batch):
    instance = batch.instances.pop("A")
    batch.instances["NewModel"] = instance
    tables = instance.tables
    dates = tables["daily"]["trading_date"].to_pylist()
    tables["daily"] = tables["daily"].set_column(3, "fill_count", [[2, 0]])
    instance.summary["fill_count"] = 2
    tables["fills"] = pa.table({
        "trading_date": [dates[0]] * 2,
        "symbol": ["ALPHA", "BETA"],
        "fill_id": ["f1", "f2"],
        "fill_quantity": [10.0, 1.0],
        "fee": [0.25, 0.75],
    })
    tables["ledger"] = pa.table({
        "trading_date": [dates[0]] * 3 + dates[1:],
        "entry_type": ["INIT", "COMMISSION", "COMMISSION", "SETTLEMENT"],
        "symbol": [None, "BETA", "ALPHA", "ALPHA"],
        "source_id": [None, "f2", "f1", None],
        "amount": [100.0, -0.75, -0.25, 11.0],
        "balance_after": [100.0, 99.25, 99.0, 110.0],
    })
    report = strategy.evaluate_strategy("batch")
    portfolio = report.metrics.query("name == 'Portfolio' and mode == 'as_booked'").iloc[0]
    assert portfolio.total == pytest.approx(0.02)
    assert portfolio.fills == 3
    assert portfolio.fees_booked == 2.0

    # Daily fees, counts and equity stay unchanged despite assigning fees to the wrong contract.
    tables["fills"] = tables["fills"].set_column(1, "symbol", [["BETA", "ALPHA"]])
    with pytest.raises(ValueError, match="COMMISSION"):
        strategy.evaluate_strategy("batch")


def test_intermediate_equity_must_match_ledger_even_when_terminal_matches(batch):
    tables = batch.instances["A"].tables
    tables["daily"] = tables["daily"].set_column(1, "equity", [[98.0, 110.0]])
    with pytest.raises(ValueError, match="Daily equity"):
        strategy.evaluate_strategy("batch")


def test_ledger_running_balance_checked_between_closes(batch):
    tables = batch.instances["A"].tables
    tables["ledger"] = tables["ledger"].set_column(5, "balance_after", [[999.0, 99.0, 110.0]])
    with pytest.raises(ValueError, match="Invalid ledger balance or opening amount"):
        strategy.evaluate_strategy("batch")


def test_unbooked_zero_fee_cannot_be_inferred(batch):
    instance = batch.instances["A"]
    tables = instance.tables
    instance.summary["total_fees"] = 0.0
    tables["daily"] = tables["daily"].set_column(2, "fees", [[0.0, 0.0]])
    tables["fills"] = tables["fills"].set_column(1, "fee", [[0.0]])
    tables["ledger"] = tables["ledger"].take([0, 2])
    with pytest.raises(ValueError, match="COMMISSION"):
        strategy.evaluate_strategy("batch")


def _nav_cases():
    metrics = pd.DataFrame({"name": ["Portfolio"], "mode": ["as_booked"], "days": [2], "years": [1.0],
                            "capital": [None], "fees_booked": [None], "fills": [None], "total": [0.0],
                            "cagr": [0.0], "vol": [0.0], "sharpe": [np.nan], "sortino": [np.nan],
                            "max_drawdown": [0.0], "max_drawdown_days": [0], "calmar": [np.nan]})
    annual = pd.DataFrame({"name": ["Portfolio"], "mode": ["as_booked"], "year": [2020], "total": [0.0]})
    curves = pd.DataFrame({"name": ["Portfolio"] * 2, "mode": ["as_booked"] * 2,
                           "date": pd.date_range("2020-01-01", periods=2), "nav": [1.0, 1.0]})
    result = {"tables": {"metrics": metrics, "annual": annual, "curves": curves},
              "excluded_instances": (), "fractional_fills": None}
    return [pytest.param({"values": [1., 1.], "index": pd.date_range("2020-01-01", periods=2),
                          "years": 1., "label": "Portfolio", "result": result}, id="flat"),
            pytest.param({"values": [0.], "index": pd.date_range("2020-01-01", periods=1),
                          "years": 1., "label": "Portfolio", "result": {"error_type": "ValueError"}},
                         id="invalid-nav")]


def _assert_tables(result, expected_tables):
    for key in ("metrics", "annual", "curves"):
        actual = getattr(result, key)
        expected = expected_tables[key]
        assert list(actual.columns) == list(expected.columns)
        pd.testing.assert_frame_equal(actual, expected, check_dtype=False, rtol=1e-12, atol=1e-15)


@pytest.mark.parametrize("case", _nav_cases())
def test_nav_synthetic_expected_values(case):
    expected = case["result"]
    series = pd.Series(case["values"], index=case["index"])
    if "error_type" in expected:
        with pytest.raises(ValueError) as excinfo:
            strategy.evaluate_nav(series, years=case["years"], name=case["label"])
        assert type(excinfo.value).__name__ == expected["error_type"]
        return
    result = strategy.evaluate_nav(series, years=case["years"], name=case["label"])
    _assert_tables(result, expected["tables"])
    assert result.excluded_instances == expected["excluded_instances"]
    assert result.fractional_fills == expected["fractional_fills"]



def test_transition_delegates(batch):
    dates = pd.to_datetime(["2020-12-31", "2021-01-04", "2021-01-05"])
    nav = pd.Series([1.01, 1.0, 1.02], index=dates)
    direct = strategy._evaluate(nav, 1.5, "AU sleeve", "as_booked", capital=100.0)
    core = strategy.evaluate_nav(nav, years=1.5, name="AU sleeve")
    pd.testing.assert_frame_equal(direct.metrics[["total", "cagr", "sharpe"]],
                                  core.metrics[["total", "cagr", "sharpe"]])
    tables = batch.instances["A"].tables
    ledger = tables["ledger"].to_pandas()
    fills = tables["fills"].to_pandas()
    daily = tables["daily"].to_pandas().set_index("trading_date")
    daily.index = pd.DatetimeIndex(daily.index)
    assert strategy._reconcile_ledger(ledger, fills, daily) is None
    with pytest.raises(ValueError):
        strategy._reconcile_ledger(ledger, fills.assign(fee=[2.0]), daily)


@pytest.mark.parametrize("plugin,provider,synthetic", [
    ("batch_fixture", "fixture", True),
    ("other", "fixture", False),
    ("batch_fixture", "unknown", False),
    ("other", "test_rows", True),
])
def test_batch_report_provenance_and_warnings(batch, plugin, provider, synthetic):
    from joseph_copilot.report import render_report

    batch.run["configuration"]["plugins"] = [plugin]
    batch.manifest = {
        "instances": [{"provenance": [{"provider": provider}]}, {}],
        "start": "2020-01-01", "end": "2020-01-02",
    }
    html = render_report("batch")
    assert ("含合成数据" in html) == synthetic
    assert ("样本性质待核实" in html) != synthetic
    assert "Mini 警告" not in html and "决策时点设置　未知" in html
    for item in batch.manifest["instances"]:
        item["decision_timing"] = "next_open"
    html = render_report("batch")
    assert "next_open 指下一根开盘" in html and "前视风险" not in html
    batch.manifest["instances"][0]["decision_timing"] = "same_close"
    batch.manifest["instances"][1]["decision_timing"] = None
    batch.instances["A"].summary["warnings"] = [{"code": "window_end_open_positions"}]
    batch.instances["B"].summary["warnings"] = [
        {"code": "execution_source_continuity_unverified"}, {"code": "<script>"},
    ]
    html = render_report("batch")
    assert "same_close、未知" in html and "前视风险" in html
    assert html.index("Mini 警告") < html.index("完整策略")
    assert "A · 期末仍有未平仓头寸" in html
    assert "B · 成交数据来源的连续性未经核实" in html
    assert "&lt;script&gt;" in html and "<script>" not in html
