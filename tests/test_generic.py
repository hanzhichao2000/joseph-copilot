"""Retrospective signal interchange independent of training and execution."""
import numpy as np
import pandas as pd
import pytest

from joseph_copilot.generic import run


@pytest.fixture
def forecasts():
    dates = pd.to_datetime(["2025-01-08", "2025-01-09", "2025-02-12", "2025-02-13", "2025-03-04"])
    labels = pd.DataFrame(dict(date=dates, symbol="0001", horizon=3, entry=dates + pd.Timedelta(days=1),
                               exit=dates + pd.Timedelta(days=4), actual=[-.02, .03, .05, -.06, .08]))
    signals = labels[["date", "symbol", "horizon"]].assign(
        available_at="", score=labels.actual, model_id="NA", fold="2025-Q1")
    return pd.concat([signals, signals.assign(model_id="Unseen", score=-signals.score)], ignore_index=True), labels


def evaluate(path, signals, labels):
    path.mkdir(parents=True, exist_ok=True)
    signals.to_csv(path / "signals.csv", index=False)
    labels.to_csv(path / "labels.csv", index=False)
    return run(path / "signals.csv", path / "labels.csv")


def test_unfamiliar_models_symbols_terms(tmp_path, forecasts):
    signals, labels = forecasts
    data = pd.concat([signals, signals.assign(symbol="Index A"), signals.assign(horizon=9)])
    targets = pd.concat([labels, labels.assign(symbol="Index A"),
                         labels.assign(horizon=9, exit=labels.exit + pd.Timedelta(days=6), actual=-labels.actual)])
    result = evaluate(tmp_path, data.sample(frac=1, random_state=42), targets)
    metrics = result["metrics"].set_index(["symbol", "horizon", "model_id"])
    assert len(metrics) == 6
    for key in [("0001", 3, "NA"), ("Index A", 3, "NA"), ("0001", 9, "Unseen")]:
        row = metrics.loc[key]
        assert row.rank_ic == row.hit_rate == 1
        assert row.mae == 0 and row.n == 5 and row.known_times == 0
        assert row.monthly_ic == {"2025-01": 1, "2025-02": 1}
        assert row.factor_return == pytest.approx(.08)
        assert np.isnan(row.icir)
    assert metrics.loc[("0001", 3, "Unseen")].rank_ic == -1
    assert set(result["exclusions"].reason) == {"insufficient_samples"}
    assert result["coverage"].excluded_months.eq(1).all()
    assert all(result[name].empty for name in ["trades", "equity", "summary", "annual"])


def test_factor_returns_weight_valid_months_equally(tmp_path):
    dates = pd.to_datetime(['2025-01-02', '2025-01-03', '2025-02-03', '2025-02-04', '2025-02-05', '2025-02-06'])
    labels = pd.DataFrame(dict(date=dates, symbol='X', horizon=1, entry=dates + pd.Timedelta(days=1),
                               exit=dates + pd.Timedelta(days=2), actual=[1., 3., 10., 20., 30., 40.]))
    signals = labels[['date', 'symbol', 'horizon']].assign(
        available_at='', score=[1., 2., 100., 200., 300., 400.], model_id='A', fold='f')
    row = evaluate(tmp_path, signals, labels)['metrics'].iloc[0]
    assert row.low_return == pytest.approx(8.)
    assert row.high_return == pytest.approx(19.)
    assert row.factor_return == pytest.approx(11.)


def test_group_counts_exclude_incomplete_months(tmp_path):
    dates = pd.to_datetime(["2025-01-02", "2025-01-03", "2025-02-03", "2025-02-04",
                            "2025-02-05", "2025-02-06"])
    labels = pd.DataFrame(dict(date=dates, symbol="X", horizon=1, entry=dates + pd.Timedelta(days=1),
                               exit=dates + pd.Timedelta(days=2), actual=[1., 3., 10., 20., 30., 40.]))
    signals = labels[["date", "symbol", "horizon"]].assign(
        available_at="", score=[1., 2., 1., 1., 1., 2.], model_id="A", fold="f")
    result = evaluate(tmp_path, signals, labels)
    groups = result["groups"].set_index("group")
    assert groups.loc["low", "n"] == groups.loc["high", "n"] == 1
    assert groups.loc["low", "mean_return"] == 1.
    assert groups.loc["high", "mean_return"] == 3.
    assert result["metrics"].iloc[0].factor_return == 2.


def test_common_months_and_missing_pairs(tmp_path, forecasts):
    signals, labels = forecasts
    signals.loc[[5, 6], "score"] = 0.
    result = evaluate(tmp_path, signals.drop(9), labels)
    assert result["metrics"].valid_months.tolist() == [1, 1]
    assert result["metrics"].n.tolist() == [4, 4]
    assert set(result["exclusions"].reason) == {
        "constant_score", "peer_constant_score", "missing_signal", "unpaired"}
    assert result["coverage"].missing_signal.sum() == 1
    result = evaluate(tmp_path, signals, labels.drop(4))
    assert result["coverage"].missing_label.sum() == 2
    assert result["metrics"].n.tolist() == [4, 4]


def test_short_labels_and_availability(tmp_path, forecasts):
    signals, labels = forecasts
    signals.loc[0, "available_at"] = "2025-01-08T12:34:56+03:00"
    labels = labels.drop(columns=["symbol", "horizon"])
    result = evaluate(tmp_path, signals, labels)
    assert result["metrics"].known_times.sum() == 1
    assert result["summary"].empty
    with pytest.raises(ValueError, match="multiple series"):
        evaluate(tmp_path, pd.concat([signals, signals.assign(symbol="I2")]), labels)


def test_definition_and_version(tmp_path, forecasts):
    signals, labels = forecasts
    labels = labels.assign(label_version="v1", return_definition="open/open")
    assert evaluate(tmp_path, signals, labels)["labels"].label_version.eq("v1").all()
    labels.loc[0, "label_version"] = "v2"
    with pytest.raises(ValueError, match="inconsistent"):
        evaluate(tmp_path, signals, labels)


@pytest.mark.parametrize("side,column,value", [
    (0, "score", "not-a-number"), (0, "horizon", 0), (0, "model_id", " "),
    (0, "fold", ""), (0, "available_at", "2025-01-08T18:00:00"),
    (1, "actual", "bad-text"), (1, "exit", "2025-01-08"),
    (1, "entry", "2025-01-10"), (1, "date", "2025-02-30"),
])
def test_bad_cell(tmp_path, forecasts, side, column, value):
    forecasts[side][column] = forecasts[side][column].astype(object)
    forecasts[side].loc[0, column] = value
    with pytest.raises(ValueError):
        evaluate(tmp_path, *forecasts)


@pytest.mark.parametrize("side,column,value", [
    (0, "score", np.nan), (0, "score", np.inf), (0, "score", -np.inf),
    (1, "actual", np.nan), (1, "actual", np.inf),
])
def test_nonfinite_values_drop_with_exclusions(tmp_path, forecasts, side, column, value):
    signals, labels = forecasts
    clean_signals = signals.copy()
    clean_labels = labels.copy()
    if side == 0:
        signals.loc[0, "score"] = value
    else:
        labels.loc[0, "actual"] = value
    result = evaluate(tmp_path, signals, labels)
    assert "icir" in result["metrics"]
    assert result["metrics"].rank_ic.notna().all()
    nonfinite = result["exclusions"].query("reason == 'non_finite_pair'")
    expected_models = {"NA"} if side == 0 else {"NA", "Unseen"}
    assert set(nonfinite.model_id) == expected_models
    assert (nonfinite.date == signals.date.iloc[0]).all()
    assert len(nonfinite) == len(expected_models)
    day = signals.date.iloc[0]
    clean = evaluate(tmp_path / "clean", clean_signals.loc[clean_signals.date != day].reset_index(drop=True),
                     clean_labels.loc[clean_labels.date != day].reset_index(drop=True))
    for key in ("n", "mae", "hits", "hit_rate", "rank_ic", "low_return", "high_return"):
        np.testing.assert_allclose(result["metrics"][key], clean["metrics"][key], equal_nan=True)
    assert result["metrics"].n.tolist() == [4, 4]


def test_grouping_options_and_unknown_option(tmp_path):
    dates = pd.to_datetime(["2025-01-02", "2025-01-03", "2025-02-03",
                            "2025-02-04", "2025-02-05", "2025-02-06"])
    labels = pd.DataFrame(dict(date=dates, symbol="AU", horizon=1, entry=dates + pd.Timedelta(days=1),
                               exit=dates + pd.Timedelta(days=2), actual=[1., 2., 10., 20., 30., 40.]))
    signals = labels[["date", "symbol", "horizon"]].assign(
        available_at="", score=[1., 2., 100., 200., 300., 400.], model_id="m", fold="f")
    eq = evaluate(tmp_path / "eq", signals, labels)
    signals_path = tmp_path / "signals.csv"
    labels_path = tmp_path / "labels.csv"
    signals.to_csv(signals_path, index=False)
    labels.to_csv(labels_path, index=False)
    from joseph_copilot.generic import run
    pooled = run(signals_path, labels_path, grouping="pooled")
    for key in ("rank_ic", "monthly_ic", "icir", "hit_rate", "mae"):
        left, right = eq["metrics"][key].iloc[0], pooled["metrics"][key].iloc[0]
        if key == "monthly_ic":
            assert left == right
        else:
            assert (np.isnan(left) and np.isnan(right)) or left == right
    assert (eq["metrics"].factor_return.iloc[0] != pooled["metrics"].factor_return.iloc[0]
            or eq["groups"].mean_return.iloc[0] != pooled["groups"].mean_return.iloc[0])
    with pytest.raises(ValueError, match="grouping"):
        run(signals_path, labels_path, grouping="tercile")


def test_wrong_keys_and_duplicates(tmp_path, forecasts):
    signals, labels = forecasts
    for left, right in [(pd.concat([signals, signals]), labels), (signals, pd.concat([labels, labels]))]:
        with pytest.raises(ValueError, match="duplicate"):
            evaluate(tmp_path, left, right)
    with pytest.raises(ValueError, match="no matching labels"):
        evaluate(tmp_path, signals, labels.assign(horizon=8))


def test_unmatched_entire_series_does_not_mask_other_results(tmp_path, forecasts):
    signals, labels = forecasts
    result = evaluate(tmp_path, pd.concat([signals, signals.assign(symbol="orphan")]),
                      pd.concat([labels, labels.assign(symbol="unused")]))
    assert len(result["metrics"]) == 2
    assert set(result["metrics"].symbol) == {"0001"}
    assert result["exclusions"].reason.value_counts().to_dict() == {
        "missing_label": 10, "no_signal_series": 5, "insufficient_samples": 2}
    assert result["coverage"].n_paired.tolist() == [5, 5, 0, 0]


def test_tied_scores_and_constant_targets(tmp_path, forecasts):
    signals, labels = forecasts
    signals.loc[[0, 1, 2], "score"] = 0.
    result = evaluate(tmp_path, signals, labels.assign(actual=0.))
    metrics = result["metrics"].set_index("model_id")
    assert metrics.valid_months.eq(0).all()
    assert metrics.rank_ic.isna().all() and metrics.icir.isna().all()
    assert metrics.loc["NA", "hits"] == 4
    assert result["groups"].query("model_id == 'NA'").n.tolist() == [0, 0]
    assert metrics.factor_return.isna().all()
    assert set(result["exclusions"].reason) == {"constant_label", "insufficient_samples"}


def test_disjoint_model_dates(tmp_path, forecasts):
    signals, labels = forecasts
    with pytest.raises(ValueError, match="common model dates"):
        evaluate(tmp_path, signals.iloc[[0, 1, 7, 8, 9]], labels)


import numpy as np
import pandas as pd
import pytest
from joseph_copilot import strategy
from test_evaluation_strategy import batch, _transfer


def _expected_nav(values, dates, years, name, mode, capital, fees, fills):
    values = np.asarray(values, dtype=float)
    dates = pd.DatetimeIndex(dates)
    years = years if years is not None else ((dates[-1] - dates[0]).days + 1) / 365.2425
    returns = np.diff(np.r_[1., values]) / np.r_[1., values[:-1]]
    cagr = values[-1] ** (1 / years) - 1
    vol = np.std(returns, ddof=1) * np.sqrt(252) if len(values) > 1 else np.nan
    if vol < 1e-12:
        vol = 0.
    downside = np.sqrt(np.mean(np.minimum(returns, 0.) ** 2))
    peak, duration, max_duration, worst = 1., 0, 0, 0.
    for value in values:
        peak = max(peak, value)
        drawdown = value / peak - 1
        worst = min(worst, drawdown)
        duration = duration + 1 if drawdown < 0 else 0
        max_duration = max(max_duration, duration)
    row = {"name": name, "mode": mode, "days": len(values), "years": years, "capital": capital,
           "fees_booked": fees, "fills": fills, "total": values[-1] - 1, "cagr": cagr, "vol": vol,
           "sharpe": returns.mean() * 252 / vol if vol > 0 else np.nan,
           "sortino": returns.mean() * np.sqrt(252) / downside if downside > 0 else np.nan,
           "max_drawdown": worst, "max_drawdown_days": max_duration,
           "calmar": cagr / -worst if worst < 0 else np.nan}
    annual = []
    previous = 1.
    for year in sorted(set(dates.year)):
        last = values[dates.year == year][-1]
        annual.append({"name": name, "mode": mode, "year": year, "total": last / previous - 1})
        previous = last
    curves = pd.DataFrame({"name": name, "mode": mode, "date": dates, "nav": values})
    return pd.DataFrame([row]), pd.DataFrame(annual), curves


def _assert_full_report(report, specs, excluded=(), fractional=None):
    tables = [_expected_nav(*spec) for spec in specs]
    for position, field in enumerate(("metrics", "annual", "curves")):
        expected = pd.concat([table[position] for table in tables], ignore_index=True)
        pd.testing.assert_frame_equal(getattr(report, field), expected, check_dtype=False, rtol=1e-12, atol=1e-12)
    assert report.excluded_instances == excluded
    assert report.fractional_fills == fractional


@pytest.mark.parametrize("values,dates,years,name", [
    ([1.01, .99, 1.03, 1.04], ["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07"], .5, "example"),
    ([.9, .99, 1.1, 1.05], ["2020-12-31", "2021-01-04", "2021-01-05", "2021-01-06"], 5., "Portfolio"),
    ([1., 1., 1.], ["2020-01-01", "2020-01-02", "2020-01-03"], None, "Portfolio"),
    ([1., .9, .95], ["2020-01-01", "2020-01-02", "2020-01-03"], None, "Portfolio"),
    (list(1.01 ** np.arange(1, 11)), list(pd.date_range("2020-01-01", periods=10)), None, "Portfolio"),
    ([1.02], ["2025-05-01"], None, "Portfolio"),
])
def test_nav_full_independent_tables(values, dates, years, name):
    dates = pd.to_datetime(dates)
    report = strategy.evaluate_nav(pd.Series(values, index=dates), years=years, name=name)
    _assert_full_report(report, [(values, dates, years, name, "as_booked", None, None, None)])


def test_balanced_transfer_full_independent_tables(batch):
    _transfer(batch.instances["A"], -10, 1)
    _transfer(batch.instances["B"], 10, 1)
    dates = pd.date_range("2020-01-01", periods=2)
    specs = [([398/400, 408/400], dates, None, "Portfolio", "as_booked", 400, 2, 2),
             ([1., 410/400], dates, None, "Portfolio", "add_back_fees", 400, 2, 2)]
    _assert_full_report(strategy.evaluate_strategy("batch"), specs, excluded=("A", "B"), fractional=0)


def test_zero_capital_full_independent_tables(batch):
    import pyarrow as pa
    instance = batch.instances["A"]
    dates = pd.date_range("2020-01-01", periods=2)
    days = dates.date.tolist()
    instance.summary = {"terminal_equity": .5, "fill_count": 0, "total_fees": 0.}
    instance.tables["daily"] = pa.table({"trading_date": days, "equity": [0., .5], "fees": [0., 0.], "fill_count": [0, 0]})
    instance.tables["fills"] = instance.tables["fills"].slice(0, 0)
    instance.tables["ledger"] = pa.table({"entry_type": ["INIT", "SETTLEMENT"], "amount": [0., .5],
        "trading_date": days, "symbol": [None, None], "source_id": [None, None], "balance_after": [0., .5]})
    batch.run["configuration"]["accounts"][0]["initial_capital"] = 300
    specs = [([299/300, 298/300], dates, None, "B", "as_booked", 300, 1, 1),
             ([1., 299/300], dates, None, "B", "add_back_fees", 300, 1, 1),
             ([299/300, 298.5/300], dates, None, "Portfolio", "as_booked", 300, 1, 1),
             ([1., 299.5/300], dates, None, "Portfolio", "add_back_fees", 300, 1, 1)]
    _assert_full_report(strategy.evaluate_strategy("batch"), specs, excluded=("A",), fractional=0)


@pytest.mark.parametrize("variant", ["nested", "fractional", "fractional_below", "commission_tolerance", "balance_tolerance"])
def test_batch_variant_full_independent_tables(batch, variant):
    import pyarrow as pa
    if variant == "nested":
        config = batch.run["configuration"]
        config["portfolio"] = {"accounts": config.pop("accounts")}
    elif variant in ("fractional", "fractional_below"):
        tables = batch.instances["A"].tables
        qty = 1.5 if variant == "fractional" else 1. + 1e-10
        tables["fills"] = tables["fills"].set_column(2, "fill_quantity", [[qty]])
    elif variant == "commission_tolerance":
        tables = batch.instances["A"].tables
        ledger = tables["ledger"].to_pydict()
        ledger["amount"][1] += .5e-7
        ledger["balance_after"] = np.cumsum(ledger["amount"]).tolist()
        tables["ledger"] = pa.table(ledger)
    else:
        tables = batch.instances["A"].tables
        ledger = tables["ledger"].to_pydict()
        ledger["balance_after"][2] += 5e-7
        tables["ledger"] = pa.table(ledger)
    dates = pd.date_range("2020-01-01", periods=2)
    specs = [([.99, 1.1], dates, None, "A", "as_booked", 100, 1, 1),
             ([1., 1.11], dates, None, "A", "add_back_fees", 100, 1, 1),
             ([299/300, 298/300], dates, None, "B", "as_booked", 300, 1, 1),
             ([1., 299/300], dates, None, "B", "add_back_fees", 300, 1, 1),
             ([398/400, 408/400], dates, None, "Portfolio", "as_booked", 400, 2, 2),
             ([1., 410/400], dates, None, "Portfolio", "add_back_fees", 400, 2, 2)]
    _assert_full_report(strategy.evaluate_strategy("batch"), specs, fractional=int(variant == "fractional"))


@pytest.mark.parametrize("field", ["score", "actual"])
@pytest.mark.parametrize("token", ["", "NaN", "inf", "+inf", "-inf"])
def test_literal_non_finite_common_dates(tmp_path, forecasts, field, token):
    signals, labels = forecasts
    ref = evaluate(tmp_path / "ref", signals[signals.date != labels.date[0]], labels.iloc[1:])
    frame = signals if field == "score" else labels
    frame[field] = frame[field].astype(object)
    frame.loc[0, field] = token
    result = evaluate(tmp_path, signals, labels)
    for key in ("metrics", "groups"):
        pd.testing.assert_frame_equal(result[key], ref[key])
    bad = result["exclusions"]
    day = bad[bad.date == labels.date[0]]
    assert dict(zip(day.model_id, day.reason)) == {
        "NA": "non_finite_pair", "Unseen": "unpaired" if field == "score" else "non_finite_pair"
    }


@pytest.mark.parametrize("field", ["score", "actual"])
@pytest.mark.parametrize("token", ["oops", "NA", "null"])
def test_invalid_numbers_locate_source(tmp_path, forecasts, field, token):
    signals, labels = forecasts
    frame = signals if field == "score" else labels
    frame[field] = frame[field].astype(object)
    frame.loc[2, field] = token
    filename = "signals.csv" if field == "score" else "labels.csv"
    with pytest.raises(ValueError, match=rf"{filename} line 4, column {field}"):
        evaluate(tmp_path, signals, labels)


def test_grouping_explanation_matches_calculation(tmp_path, forecasts):
    from joseph_copilot.signal_report import render_signal_report

    def render(data):
        return render_signal_report(data, demo=False, source_sha256="0" * 64)

    default = evaluate(tmp_path, *forecasts)
    assert "再对月份等权平均" in render(default)
    pooled = run(tmp_path / "signals.csv", tmp_path / "labels.csv", grouping="pooled")
    html = render(pooled)
    assert "全样本按预测值分组" in html
    assert "再对月份等权平均" not in html and "高低组均有数据的月份" not in html
    pooled["groups"].attrs.clear()
    assert "请核对计算分组收益" in render(pooled)


def test_cli_locates_multiline_csv_record(tmp_path, forecasts):
    import json
    import subprocess
    import sys

    signals, labels = forecasts
    labels["actual"] = labels.actual.astype(object)
    labels.loc[1, "actual"] = "bad\nnumber"
    signals.to_csv(tmp_path / "input.csv", index=False)
    labels.to_csv(tmp_path / "returns.csv", index=False)
    result = subprocess.run([sys.executable, "-m", "joseph_copilot.copilot", "evaluate",
                             "input.csv", "--labels", "returns.csv", "--output", "out"],
                            cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 1 and not (tmp_path / "out").exists()
    assert "returns.csv line 3, column actual" in json.loads(result.stderr)["error"]
