import json
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

CLI = [sys.executable, "-m", "joseph_copilot.copilot"]


def run_cli(*args):
    return subprocess.run([*CLI, *map(str, args)], capture_output=True, text=True)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf-8")
    return path


def _assert_error(result, *needles):
    assert result.returncode == 1, result.stdout + result.stderr
    message = json.loads(result.stderr)["error"]
    for needle in needles:
        assert needle in message, message
    return message


# ---------------------------------------------------------------- layer 1 factor

def test_factor_cross_sectional_cli_outputs(tmp_path):
    samples = write(tmp_path / "factor.csv", """
timestamp,symbol,score,forward_return
2025-01-02,A,1,0.01
2025-01-02,B,2,0.02
2025-01-03,A,1,0.05
2025-01-03,B,2,0.02
2025-01-03,C,nan,0.04
""")
    out = tmp_path / "factor-out"
    result = run_cli("evaluate", samples, "--target", "factor", "--mode", "cross_sectional", "--output", out)
    assert result.returncode == 0, result.stderr
    info = json.loads(result.stdout)
    assert info == json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert info["target"] == "factor" and info["mode"] == "cross_sectional"
    assert info["events"] == 4 and info["valid_periods"] == 2 and info["periods"] == 2
    assert info["non_finite_dropped"] == 1
    assert len(info["input_sha256"]) == 64
    assert (out / "report.html").is_file()
    summary = pd.read_csv(out / "summary.csv").iloc[0]
    assert summary.events == 4 and summary.valid_periods == 2
    assert summary.rank_ic == pytest.approx(0)
    assert summary.icir == pytest.approx(0)
    assert summary.spread_bps == pytest.approx(-100)
    assert summary.directional_bps == pytest.approx(250)
    periods = pd.read_csv(out / "periods.csv")
    assert periods.period.tolist() == ["2025-01-02T00:00:00", "2025-01-03T00:00:00"]
    assert periods.events.tolist() == [2, 2]
    html = (out / "report.html").read_text(encoding="utf-8")
    assert "因子评估" in html and "第 1 层" in html and "<script" not in html
    assert "不能证明未来预测能力" in html


def test_factor_time_series_and_event_strength_modes(tmp_path):
    series = write(tmp_path / "series.csv", """
timestamp,score,forward_return
2025-01-30,1,0.01
2025-02-03,2,0.03
2025-02-04,1,0.01
""")
    out = tmp_path / "ts"
    result = run_cli("evaluate", series, "--target", "factor", "--mode", "time_series", "--output", out)
    assert result.returncode == 0, result.stderr
    summary = pd.read_csv(out / "summary.csv").iloc[0]
    assert summary.events == 3 and summary.valid_periods == 1
    assert summary.rank_ic == pytest.approx(1)
    assert summary.spread_bps == pytest.approx(200)
    assert summary.directional_bps == pytest.approx(500 / 3)
    periods = pd.read_csv(out / "periods.csv")
    assert periods.period.tolist() == ["2025-01", "2025-02"]

    events = write(tmp_path / "events.csv", """
timestamp,score,direction,forward_return
2025-01-02,-1,-1,-0.01
2025-01-03,-3,-1,-0.03
2025-01-06,2,1,0.02
""")
    out = tmp_path / "events-out"
    # --mode selects factor when --target is omitted.
    result = run_cli("evaluate", events, "--mode", "event_strength", "--output", out)
    assert result.returncode == 0, result.stderr
    info = json.loads(result.stdout)
    assert info["target"] == "factor" and info["mode"] == "event_strength"
    summary = pd.read_csv(out / "summary.csv").iloc[0]
    assert summary.events == 3 and summary.valid_periods == 1
    assert summary.rank_ic == pytest.approx(1)
    assert summary.spread_bps == pytest.approx(200)
    assert summary.directional_bps == pytest.approx(200)


def test_factor_validation_errors(tmp_path):
    samples = write(tmp_path / "factor.csv", """
timestamp,symbol,score,forward_return
2025-01-02,A,1,0.01
""")
    out = tmp_path / "out"
    missing_mode = run_cli("evaluate", samples, "--target", "factor", "--output", out)
    _assert_error(missing_mode, "--mode", "cross_sectional")
    assert not out.exists()

    directory = tmp_path / "dir"
    directory.mkdir()
    _assert_error(run_cli("evaluate", directory, "--target", "factor", "--mode", "time_series", "--output", out),
                  "CSV")
    no_symbol = write(tmp_path / "no-symbol.csv", """
timestamp,score,forward_return
2025-01-02,1,0.01
""")
    _assert_error(run_cli("evaluate", no_symbol, "--target", "factor", "--mode", "cross_sectional", "--output", out),
                  "symbol")
    no_direction = write(tmp_path / "no-direction.csv", """
timestamp,score,forward_return
2025-01-02,1,0.01
""")
    _assert_error(run_cli("evaluate", no_direction, "--target", "factor", "--mode", "event_strength", "--output", out),
                  "direction")
    bad_number = write(tmp_path / "bad-number.csv", """
timestamp,score,forward_return
2025-01-02,bad,0.01
""")
    _assert_error(run_cli("evaluate", bad_number, "--target", "factor", "--mode", "time_series", "--output", out),
                  "numeric")
    _assert_error(run_cli("evaluate", samples, "--target", "factor", "--mode", "time_series",
                          "--labels", tmp_path / "labels.csv", "--output", out), "--labels")
    _assert_error(run_cli("evaluate", samples, "--target", "factor", "--mode", "time_series",
                          "--returns", tmp_path / "returns.csv", "--output", out), "--returns")
    assert not out.exists()


# ------------------------------------------------------------- layer 2 portfolio

WEIGHTS = """
date,510050,510300
2025-01-02,1,0
2025-01-03,0.5,0.5
2025-01-06,0,0
"""

RETURNS = """
date,510050,510300
2025-01-02,,
2025-01-03,0.02,0.03
2025-01-06,-0.10,0.10
"""


def test_portfolio_weights_directory_and_file(tmp_path):
    folder = tmp_path / "portfolio"
    write(folder / "weights.csv", WEIGHTS)
    write(folder / "returns.csv", RETURNS)
    out = tmp_path / "portfolio-out"
    result = run_cli("evaluate", folder, "--target", "portfolio", "--output", out)
    assert result.returncode == 0, result.stderr
    info = json.loads(result.stdout)
    assert info["target"] == "portfolio" and info["method"] == "weights"
    assert info["start"] == "2025-01-02" and info["end"] == "2025-01-06"
    assert info["days"] == 3 and info["assets"] == ["510050", "510300"]
    assert info["total"] == pytest.approx(0.02) and info["max_drawdown"] == pytest.approx(0)
    assert info["synthetic"] is False
    assert len(info["primary_sha256"]) == 64 and len(info["secondary_sha256"]) == 64
    metrics = pd.read_csv(out / "metrics.csv")
    assert metrics.shape[0] == 1
    assert metrics.iloc[0]["mode"] == "frictionless" and metrics.iloc[0]["name"] == "Ideal portfolio"
    assert metrics.iloc[0]["total"] == pytest.approx(0.02)
    assert pd.isna(metrics.iloc[0]["fees_booked"]) and pd.isna(metrics.iloc[0]["fills"])
    nav = pd.read_csv(out / "nav.csv")
    assert nav.date.tolist() == ["2025-01-02", "2025-01-03", "2025-01-06"]
    assert nav.nav.tolist() == pytest.approx([1.0, 1.02, 1.02])
    annual = pd.read_csv(out / "annual.csv")
    assert annual.year.tolist() == [2025] and annual.total.tolist() == pytest.approx([0.02])
    html = (out / "report.html").read_text(encoding="utf-8")
    assert "理想组合" in html and "第 2 层" in html and "无手续费" in html and "<script" not in html
    assert "510050" in html and "510300" in html

    file_out = tmp_path / "file-out"
    second = run_cli("evaluate", folder / "weights.csv", "--returns", folder / "returns.csv",
                     "--target", "portfolio", "--output", file_out)
    assert second.returncode == 0, second.stderr
    assert json.loads(second.stdout)["method"] == "weights"
    assert pd.read_csv(file_out / "nav.csv").nav.tolist() == pytest.approx([1.0, 1.02, 1.02])


def test_portfolio_equal_weight_directory_and_inference(tmp_path):
    folder = tmp_path / "equal"
    write(folder / "eligible.csv", """
date,A,B
2025-01-02,true,true
2025-01-03,false,false
2025-01-06,true,false
""")
    write(folder / "levels.csv", """
date,A,B
2025-01-02,1.0,2.0
2025-01-03,1.1,2.2
2025-01-06,1.21,2.42
""")
    out = tmp_path / "equal-out"
    result = run_cli("evaluate", folder, "--target", "portfolio", "--output", out)
    assert result.returncode == 0, result.stderr
    info = json.loads(result.stdout)
    assert info["method"] == "equal_weight" and info["total"] == pytest.approx(0.21)
    nav = pd.read_csv(out / "nav.csv")
    assert nav.nav.tolist() == pytest.approx([1.0, 1.1, 1.21])
    assert pd.read_csv(out / "metrics.csv").iloc[0]["mode"] == "frictionless"
    html = (out / "report.html").read_text(encoding="utf-8")
    assert "等权" in html and "第 2 层" in html

    inferred = tmp_path / "inferred"
    result = run_cli("evaluate", folder / "eligible.csv", "--levels", folder / "levels.csv",
                     "--output", inferred)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["method"] == "equal_weight"
    assert pd.read_csv(inferred / "nav.csv").nav.tolist() == pytest.approx([1.0, 1.1, 1.21])

    with_returns = tmp_path / "mixed"
    write(with_returns / "weights.csv", WEIGHTS)
    write(with_returns / "returns.csv", RETURNS)
    write(with_returns / "eligible.csv", (folder / "eligible.csv").read_text(encoding="utf-8"))
    write(with_returns / "levels.csv", (folder / "levels.csv").read_text(encoding="utf-8"))
    ambiguous = run_cli("evaluate", with_returns, "--target", "portfolio", "--output", tmp_path / "amb")
    _assert_error(ambiguous, "--method")


def test_portfolio_validation_errors(tmp_path):
    weights = write(tmp_path / "weights.csv", """
date,A,B
2025-01-02,1,0
2025-01-03,0,0
""")
    returns = write(tmp_path / "returns.csv", """
date,A,B
2025-01-02,0.01,0.01
2025-01-03,0.02,0.02
""")
    out = tmp_path / "out"
    missing_returns = run_cli("evaluate", weights, "--target", "portfolio", "--output", out)
    _assert_error(missing_returns, "--returns", "--target portfolio")
    negative = write(tmp_path / "negative.csv", """
date,A,B
2025-01-02,-0.1,1.1
2025-01-03,0,0
""")
    _assert_error(run_cli("evaluate", negative, "--returns", returns, "--output", out),
                  "理想组合", "weights")
    over = write(tmp_path / "over.csv", """
date,A,B
2025-01-02,0.8,0.8
2025-01-03,0,0
""")
    _assert_error(run_cli("evaluate", over, "--returns", returns, "--output", out),
                  "理想组合", "weights")
    bad_date = write(tmp_path / "bad-date.csv", """
date,A,B
2025-01-02,0,0
2025-01-07,0,0
""")
    _assert_error(run_cli("evaluate", weights, "--returns", bad_date, "--output", out), "date", "完全一致")
    bad_asset = write(tmp_path / "bad-asset.csv", """
date,A,C
2025-01-02,0.01,0.01
2025-01-03,0.02,0.02
""")
    _assert_error(run_cli("evaluate", weights, "--returns", bad_asset, "--output", out), "资产列")
    bad_text = write(tmp_path / "bad-text.csv", """
date,A,B
2025-01-02,0.01,0.01
2025-01-03,oops,0.02
""")
    _assert_error(run_cli("evaluate", weights, "--returns", bad_text, "--output", out), "非数值")
    folder = tmp_path / "folder"
    folder.mkdir()
    _assert_error(run_cli("evaluate", folder, "--target", "portfolio",
                          "--returns", returns, "--output", out), "目录")
    _assert_error(run_cli("evaluate", weights, "--returns", returns, "--target", "portfolio",
                          "--method", "equal_weight", "--output", out), "--levels")
    _assert_error(run_cli("evaluate", weights, "--returns", returns, "--mode", "time_series",
                          "--output", out), "--returns")
    eligible = write(tmp_path / "eligible.csv", """
date,A
2025-01-02,yes
2025-01-03,false
""")
    levels = write(tmp_path / "levels.csv", """
date,A
2025-01-02,1.0
2025-01-03,1.1
""")
    _assert_error(run_cli("evaluate", eligible, "--levels", levels, "--output", out), "true")
    _assert_error(run_cli("evaluate", weights, "--returns", returns, "--levels", levels,
                          "--target", "portfolio", "--output", out), "不能同时使用")
    _assert_error(run_cli("evaluate", folder, "--target", "mini", "--mode", "time_series",
                          "--output", out), "--mode")
    assert not out.exists()


def test_portfolio_python_api():
    from joseph_copilot import portfolio

    dates = pd.date_range("2025-01-02", periods=3)
    weights = pd.DataFrame({"A": [1.0, 0.5, 0.0], "B": [0.0, 0.5, 0.0]}, index=dates)
    returns = pd.DataFrame({"A": [np.nan, 0.02, -0.10], "B": [np.nan, 0.03, 0.10]}, index=dates)
    result = portfolio.evaluate_portfolio(weights, returns)
    row = result.metrics.iloc[0]
    assert row["name"] == "Ideal portfolio" and row["mode"] == "frictionless"
    assert row["total"] == pytest.approx(0.02)
    assert result.curves.nav.tolist() == pytest.approx([1.0, 1.02, 1.02])
    assert result.metrics.fees_booked.isna().all() and result.metrics.fills.isna().all()
    with pytest.raises(ValueError, match="DatetimeIndex"):
        portfolio.evaluate_portfolio(weights.reset_index(drop=True), returns.reset_index(drop=True))
    with pytest.raises(ValueError, match="理想组合"):
        portfolio.evaluate_portfolio(weights.assign(A=[-1.0, 0.5, 0.0]), returns)

    eligible = pd.DataFrame({"A": [True, False, True], "B": [True, False, False]}, index=dates)
    levels = pd.DataFrame({"A": [1.0, 1.1, 1.21], "B": [2.0, 2.2, 2.42]}, index=dates)
    equal = portfolio.evaluate_equal_weight(eligible, levels)
    assert equal.metrics.iloc[0]["name"] == "Equal-weight ideal"
    assert equal.metrics.iloc[0]["mode"] == "frictionless"
    assert equal.curves.nav.tolist() == pytest.approx([1.0, 1.1, 1.21])
    with pytest.raises(ValueError, match="理想组合"):
        portfolio.evaluate_equal_weight(eligible.astype(int), levels)
