import json
import subprocess
import sys

from joseph_copilot.demo import synthetic_pair

CLI = [sys.executable, "-m", "joseph_copilot.copilot"]


def run_cli(*args):
    return subprocess.run([*CLI, *map(str, args)], capture_output=True, text=True)


def assert_table_flags(report, headers):
    flag = ('<p class="table-flag">SYNTHETIC — workflow check only ｜ '
            '合成数据，仅验证流程，不能推断模型表现</p>')
    for header in headers:
        marker = f"<th>{header}</th>"
        start = report[: report.index(marker)].rindex('<div class="scroll">')
        assert report[:start].rstrip().endswith(flag), header


def write_pair(directory):
    signals, labels = synthetic_pair()
    signals_path = directory / "signals.csv"
    labels_path = directory / "labels.csv"
    signals.to_csv(signals_path, index=False)
    labels.to_csv(labels_path, index=False)
    return signals_path, labels_path


def test_demo_offline(tmp_path):
    out = tmp_path / "demo"
    result = run_cli("evaluate", "--demo", "--output", out)
    assert result.returncode == 0, result.stderr
    info = json.loads(result.stdout)
    assert info["synthetic"] is True
    assert info["replay"] == "signals_only"
    assert info["symbols"] == ["DEMO"]
    report = (out / "report.html").read_text(encoding="utf-8")
    assert "合成" in report
    assert_table_flags(report, ("共同样本", "方向命中率", "信号组", "月份"))
    assert report.count("<svg") == 5
    assert "<script" not in report
    for chart in ("月度 Rank IC 柱状图", "累计 Rank IC 曲线", "高 / 低信号组平均收益对比",
                  "信号值与未来收益散点", "信号与未来收益时间序列"):
        assert f"<strong>{chart}</strong>" in report
    assert "joseph-copilot evaluate predictions.csv --labels outcomes.csv" in report
    assert (out / "run.json").is_file()
    header = (out / "metrics.csv").read_text(encoding="utf-8").splitlines()[0]
    for column in ("rank_ic", "mae", "hit_rate", "factor_return"):
        assert column in header


def test_demo_is_deterministic(tmp_path):
    first, second = synthetic_pair()
    signals, _ = synthetic_pair()
    assert first.equals(signals)


def test_paired_own_data(tmp_path):
    signals_path, labels_path = write_pair(tmp_path)
    out = tmp_path / "paired"
    result = run_cli("evaluate", signals_path, "--labels", labels_path, "--output", out)
    assert result.returncode == 0, result.stderr
    info = json.loads(result.stdout)
    assert info["synthetic"] is None
    assert info["models"] == ["demo_reversal", "demo_trend"]
    assert info["labels_sha256"]
    assert (out / "coverage.csv").is_file()
    report = (out / "report.html").read_text(encoding="utf-8")
    assert "SYNTHETIC — workflow check only" not in report
    assert report.count("<svg") == 5


def test_duplicate_keys_rejected(tmp_path):
    signals_path, labels_path = write_pair(tmp_path)
    lines = signals_path.read_text(encoding="utf-8").splitlines()
    signals_path.write_text("\n".join([lines[0], lines[1], lines[1], *lines[2:]]) + "\n", encoding="utf-8")
    result = run_cli("evaluate", signals_path, "--labels", labels_path, "--output", tmp_path / "out")
    assert result.returncode == 1
    assert "duplicate" in result.stderr


def test_date_order_rejected(tmp_path):
    signals_path, labels_path = write_pair(tmp_path)
    lines = labels_path.read_text(encoding="utf-8").splitlines()
    parts = lines[1].split(",")
    parts[2] = parts[0]
    lines[1] = ",".join(parts)
    labels_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = run_cli("evaluate", signals_path, "--labels", labels_path, "--output", tmp_path / "out")
    assert result.returncode == 1
    assert "date < entry < exit" in result.stderr


def test_malformed_date_identifies_value(tmp_path):
    signals_path, labels_path = write_pair(tmp_path)
    lines = labels_path.read_text(encoding="utf-8").splitlines()
    parts = lines[1].split(",")
    parts[0] = "2025/03/03"
    lines[1] = ",".join(parts)
    labels_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = run_cli("evaluate", signals_path, "--labels", labels_path, "--output", tmp_path / "out")
    assert result.returncode == 1
    assert "2025/03/03" in result.stderr


def test_calendar_invalid_date_rejected(tmp_path):
    signals_path, labels_path = write_pair(tmp_path)
    lines = labels_path.read_text(encoding="utf-8").splitlines()
    parts = lines[1].split(",")
    parts[0] = "2025-02-30"
    lines[1] = ",".join(parts)
    labels_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = run_cli("evaluate", signals_path, "--labels", labels_path, "--output", tmp_path / "out")
    assert result.returncode == 1
    assert "invalid calendar date" in result.stderr


def test_out_of_order_labels_identify_rows(tmp_path):
    signals_path, labels_path = write_pair(tmp_path)
    lines = labels_path.read_text(encoding="utf-8").splitlines()
    first = lines[1].split(",")
    second = lines[2].split(",")
    first[1] = "2025-03-10"
    first[2] = "2025-03-11"
    second[1] = "2025-03-05"
    lines[1] = ",".join(first)
    lines[2] = ",".join(second)
    labels_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = run_cli("evaluate", signals_path, "--labels", labels_path, "--output", tmp_path / "out")
    assert result.returncode == 1
    assert "out-of-order" in result.stderr
    assert "2025-03-04" in result.stderr
    assert "2025-03-05" in result.stderr


def test_missing_labels_gives_diagnostics_only(tmp_path):
    signals, _ = synthetic_pair()
    signals_path = tmp_path / "signals.csv"
    signals.to_csv(signals_path, index=False)
    out = tmp_path / "out"
    result = run_cli("evaluate", signals_path, "--output", out)
    assert result.returncode == 1
    assert "输入诊断" in result.stderr
    assert not out.exists()


def test_mini_batch_core_import_failure_hint(tmp_path):
    batch = tmp_path / "batch"
    batch.mkdir()
    (batch / "run.json").write_text("{}", encoding="utf-8")
    (batch / "manifest.json").write_text(
        json.dumps({"instances": [], "start": "2025-01-01", "end": "2025-02-01"}), encoding="utf-8")
    # Simulate a missing dependency even when the test environment has Mini.
    code = ("import sys; sys.modules['joseph_mini'] = None; "
            "from joseph_copilot.copilot import main; sys.exit(main())")
    result = subprocess.run(
        [sys.executable, "-c", code, "evaluate", str(batch), "--target", "mini", "--output", str(tmp_path / "out")],
        capture_output=True, text=True,
    )
    assert result.returncode == 1
    assert "joseph-mini" in result.stderr
    assert "git+https://github.com/hanzhichao2000/joseph-copilot.git" in result.stderr
    assert "joseph-copilot[mini]" not in result.stderr
    assert "--target mini" in result.stderr
    assert "evaluate --demo" not in result.stderr


def test_directory_requires_explicit_target_and_paired_retry(tmp_path):
    signals, labels = write_pair(tmp_path)
    (tmp_path / "run.json").write_text("{}")
    (tmp_path / "manifest.json").write_text("{}")
    output = tmp_path / "out"
    ambiguous = run_cli("evaluate", tmp_path, "--output", output)
    assert ambiguous.returncode == 1
    assert "--target paired" in ambiguous.stderr and "--target mini" in ambiguous.stderr
    assert not output.exists()
    labels.unlink()
    failed = run_cli("evaluate", tmp_path, "--target", "paired", "--output", output)
    assert failed.returncode == 1 and "labels.csv" in failed.stderr
    assert not output.exists()
    write_pair(tmp_path)
    retried = run_cli("evaluate", tmp_path, "--target", "paired", "--output", output)
    assert retried.returncode == 0, retried.stderr
    assert (output / "report.html").is_file()


def test_partial_write_retries_same_target_in_new_directory(tmp_path, monkeypatch, capsys):
    from pathlib import Path
    from joseph_copilot import copilot

    write_pair(tmp_path)
    args = ["evaluate", str(tmp_path), "--target", "paired", "--output"]
    first = tmp_path / "first"
    retry = tmp_path / "retry"
    original = Path.write_text

    def interrupted(path, *args, **kwargs):
        if path == first / "run.json":
            raise PermissionError("private detail")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", interrupted)
    assert copilot.main([*args, str(first)]) == 1
    error = json.loads(capsys.readouterr().err)["error"]
    assert "新的 --output" in error and "private detail" not in error
    partial = (first / "report.html").read_bytes()
    assert copilot.main([*args, str(retry)]) == 0
    assert (retry / "run.json").is_file()
    assert (first / "report.html").read_bytes() == partial
    assert not (first / "run.json").exists()


def test_mini_target_does_not_switch_to_paired(tmp_path, monkeypatch):
    from argparse import Namespace
    from joseph_copilot import copilot, report
    import pytest

    write_pair(tmp_path)
    (tmp_path / "run.json").write_text("{}")
    output = tmp_path / "out"
    args = Namespace(signals=tmp_path, labels=None, target="mini", demo=False, output=output)
    with pytest.raises(ValueError, match="manifest.json"):
        copilot._evaluate(args)
    assert not output.exists()
    (tmp_path / "manifest.json").write_text("{}")
    monkeypatch.setattr(report, "write_batch_report", lambda source, dest: {"source": str(source)})
    assert copilot._evaluate(args) == {"source": str(tmp_path)}


def test_labels_explicitly_select_paired_directory(tmp_path):
    _, labels = write_pair(tmp_path)
    (tmp_path / "run.json").write_text("{}")
    (tmp_path / "manifest.json").write_text("{}")
    result = run_cli("evaluate", tmp_path, "--labels", labels, "--output", tmp_path / "out")
    assert result.returncode == 0, result.stderr


import numpy as np
import pandas as pd
import pyarrow as pa
import pytest
from joseph_copilot import strategy
from test_evaluation_strategy import batch


@pytest.mark.parametrize("years", [0., -1., np.nan, np.inf])
def test_nav_invalid_years(years):
    with pytest.raises(ValueError):
        strategy.evaluate_nav(pd.Series([1.01], index=pd.date_range("2020-01-01", periods=1)), years=years)


def test_nav_single_day_and_negative():
    dates = pd.date_range("2020-01-01", periods=1)
    report = strategy.evaluate_nav(pd.Series([1.02], index=dates), years=1, name="example")
    row = report.metrics.iloc[0]
    assert row["name"] == "example" and row.days == 1
    assert row.total == pytest.approx(.02) and row.cagr == pytest.approx(.02)
    assert pd.isna(row.vol) and pd.isna(row.sharpe) and pd.isna(row.sortino)
    assert row.max_drawdown == 0 and row.max_drawdown_days == 0 and pd.isna(row.calmar)
    assert report.annual.total.item() == pytest.approx(.02)
    np.testing.assert_allclose(report.curves.nav, [1.02])
    with pytest.raises(ValueError):
        strategy.evaluate_nav(pd.Series([-1.], index=dates))


@pytest.mark.parametrize("quantity", [0., -1.])
def test_invalid_fill_quantity(batch, quantity):
    tables = batch.instances["A"].tables
    tables["fills"] = tables["fills"].set_column(2, "fill_quantity", [[quantity]])
    with pytest.raises(ValueError, match="quantity"):
        strategy.evaluate_strategy("batch")


def test_fractional_fill_below_threshold(batch):
    tables = batch.instances["A"].tables
    tables["fills"] = tables["fills"].set_column(2, "fill_quantity", [[1. + 1e-10]])
    assert strategy.evaluate_strategy("batch").fractional_fills == 0


@pytest.mark.parametrize("delta,valid", [(0.5e-7, True), (2e-7, False)])
def test_commission_tolerance(batch, delta, valid):
    tables = batch.instances["A"].tables
    ledger = tables["ledger"].to_pydict()
    ledger["amount"][1] += delta
    ledger["balance_after"] = np.cumsum(ledger["amount"]).tolist()
    tables["ledger"] = pa.table(ledger)
    if valid:
        assert strategy.evaluate_strategy("batch").metrics.shape[0] == 6
    else:
        with pytest.raises(ValueError, match="COMMISSION"):
            strategy.evaluate_strategy("batch")


@pytest.mark.parametrize("delta,valid", [(5e-7, True), (1e-5, False)])
def test_ledger_balance_tolerance(batch, delta, valid):
    tables = batch.instances["A"].tables
    ledger = tables["ledger"].to_pydict()
    ledger["balance_after"][2] += delta
    tables["ledger"] = pa.table(ledger)
    if valid:
        assert strategy.evaluate_strategy("batch").metrics.shape[0] == 6
    else:
        with pytest.raises(ValueError, match="balance"):
            strategy.evaluate_strategy("batch")


@pytest.mark.parametrize("kind", ["unknown_fill", "duplicate_fill", "unsupported", "not_init", "terminal"])
def test_invalid_batch_records(batch, kind):
    instance = batch.instances["A"]
    tables = instance.tables
    if kind == "duplicate_fill":
        tables["fills"] = pa.concat_tables([tables["fills"], tables["fills"]])
        instance.summary["fill_count"] = 2
        tables["daily"] = tables["daily"].set_column(3, "fill_count", [[2, 0]])
        tables["daily"] = tables["daily"].set_column(2, "fees", [[2., 0.]])
        instance.summary["total_fees"] = 2.
    elif kind == "terminal":
        instance.summary["terminal_equity"] += 1
    else:
        ledger = tables["ledger"].to_pydict()
        if kind == "unknown_fill":
            ledger["entry_type"][2], ledger["source_id"][2] = "FILL_PNL", "missing"
        elif kind == "unsupported":
            ledger["entry_type"][2] = "FEE_ADJUSTMENT"
        else:
            ledger["entry_type"][0] = "SETTLEMENT"
        tables["ledger"] = pa.Table.from_pydict(ledger, schema=tables["ledger"].schema)
    with pytest.raises(ValueError):
        strategy.evaluate_strategy("batch")


def test_boolean_initial_capital_rejected(batch):
    batch.run["configuration"]["accounts"][0]["initial_capital"] = True
    with pytest.raises(ValueError):
        strategy.evaluate_strategy("batch")


def test_zero_capital_sleeve_excluded(batch):
    instance = batch.instances["A"]
    dates = instance.tables["daily"]["trading_date"].to_pylist()
    instance.summary = {"terminal_equity": .5, "fill_count": 0, "total_fees": 0.}
    instance.tables["daily"] = pa.table({"trading_date": dates, "equity": [0., .5],
                                         "fees": [0., 0.], "fill_count": [0, 0]})
    instance.tables["fills"] = instance.tables["fills"].slice(0, 0)
    instance.tables["ledger"] = pa.table({"entry_type": ["INIT", "SETTLEMENT"], "amount": [0., .5],
        "trading_date": dates, "symbol": [None, None], "source_id": [None, None], "balance_after": [0., .5]})
    batch.run["configuration"]["accounts"][0]["initial_capital"] = 300
    report = strategy.evaluate_strategy("batch")
    assert report.excluded_instances == ("A",)
    assert set(report.metrics.name) == {"B", "Portfolio"}
    assert report.metrics.query("name == 'Portfolio' and mode == 'as_booked'").total.item() == pytest.approx(-1.5 / 300)


def test_strategy_synthetic_expected_values(batch):
    result = strategy.evaluate_strategy("synthetic")
    names = ["A", "A", "B", "B", "Portfolio", "Portfolio"]
    modes = ["as_booked", "add_back_fees"] * 3
    totals = [.1, .11, -2 / 300, -1 / 300, .02, .025]
    assert list(result.metrics.columns) == ["name", "mode", "days", "years", "capital", "fees_booked",
                                            "fills", "total", "cagr", "vol", "sharpe", "sortino",
                                            "max_drawdown", "max_drawdown_days", "calmar"]
    assert result.metrics.name.tolist() == names
    assert result.metrics["mode"].tolist() == modes
    np.testing.assert_allclose(result.metrics.total, totals, rtol=1e-12, atol=1e-15)
    for row, (first, last), capital, fees, fills in zip(
        result.metrics.itertuples(), [(.99, 1.1), (1., 1.11), (299/300, 298/300),
        (1., 299/300), (398/400, 408/400), (1., 410/400)],
        [100, 100, 300, 300, 400, 400], [1, 1, 1, 1, 2, 2], [1, 1, 1, 1, 2, 2], strict=True
    ):
        returns = np.array([first - 1, last / first - 1])
        years = 2 / 365.2425
        cagr = last ** (1 / years) - 1
        vol = returns.std(ddof=1) * np.sqrt(252)
        downside = np.sqrt(np.mean(np.minimum(returns, 0) ** 2))
        drawdown = min(0., first - 1, last / max(1., first) - 1)
        assert (row.days, row.capital, row.fees_booked, row.fills) == (2, capital, fees, fills)
        assert row.years == pytest.approx(years) and row.cagr == pytest.approx(cagr)
        assert row.vol == pytest.approx(vol) and row.sharpe == pytest.approx(returns.mean() * 252 / vol)
        assert row.sortino == pytest.approx(returns.mean() * np.sqrt(252) / downside) if downside else np.isnan(row.sortino)
        assert row.max_drawdown == pytest.approx(drawdown)
        assert row.max_drawdown_days == (2 if last < max(1., first) and first < 1 else int(first < 1 or last < first))
        assert row.calmar == pytest.approx(cagr / -drawdown) if drawdown < 0 else np.isnan(row.calmar)
    annual = pd.DataFrame({"name": names, "mode": modes, "year": [2020] * 6, "total": totals})
    pd.testing.assert_frame_equal(result.annual, annual, check_dtype=False, rtol=1e-12, atol=1e-15)
    curves = pd.DataFrame({"name": [n for n in names for _ in range(2)],
                           "mode": [m for m in modes for _ in range(2)],
                           "date": list(pd.date_range("2020-01-01", periods=2)) * 6,
                           "nav": [.99, 1.1, 1., 1.11, 299/300, 298/300, 1., 299/300,
                                   398/400, 408/400, 1., 410/400]})
    pd.testing.assert_frame_equal(result.curves, curves, check_dtype=False, rtol=1e-12, atol=1e-15)
    assert tuple(result.excluded_instances) == ()
    assert result.fractional_fills == 0
