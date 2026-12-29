import json
import subprocess
import sys

import pandas as pd
import pytest
from joseph_copilot import strategy

CLI = [sys.executable, "-m", "joseph_copilot.copilot"]


def run_cli(*args):
    return subprocess.run([*CLI, *map(str, args)], capture_output=True, text=True)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf-8")
    return path


def _error(result):
    assert result.returncode == 1, result.stdout + result.stderr
    return json.loads(result.stderr)["error"]


def test_factor_cli_cross_sectional(tmp_path):
    samples = write(tmp_path / "factor.csv", """
timestamp,symbol,score,forward_return
2025-01-02,A,1,0.01
2025-01-02,B,2,0.02
2025-01-03,A,1,0.05
2025-01-03,B,2,0.02
2025-01-03,C,nan,0.04
""")
    out = tmp_path / "out"
    result = run_cli("evaluate", samples, "--target", "factor", "--mode", "cross_sectional", "--output", out)
    assert result.returncode == 0, result.stderr
    info = json.loads(result.stdout)
    assert info == json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert info["target"] == "factor" and info["mode"] == "cross_sectional"
    assert info["events"] == 4 and info["valid_periods"] == 2 and info["non_finite_dropped"] == 1
    summary = pd.read_csv(out / "summary.csv").iloc[0]
    assert summary.events == 4 and summary.valid_periods == 2
    assert summary.rank_ic == pytest.approx(0) and summary.icir == pytest.approx(0)
    assert summary.spread_bps == pytest.approx(-100) and summary.directional_bps == pytest.approx(250)
    periods = pd.read_csv(out / "periods.csv")
    assert periods.events.tolist() == [2, 2]
    assert {item.name for item in out.iterdir()} == {"summary.csv", "periods.csv", "run.json"}


def test_factor_cli_time_series_and_event_strength(tmp_path):
    series = write(tmp_path / "series.csv", """
timestamp,score,forward_return
2025-01-30,1,0.01
2025-02-03,2,0.03
2025-02-04,1,0.01
""")
    out = tmp_path / "ts"
    result = run_cli("evaluate", series, "--mode", "time_series", "--output", out)
    assert result.returncode == 0, result.stderr
    summary = pd.read_csv(out / "summary.csv").iloc[0]
    assert summary.events == 3 and summary.valid_periods == 1
    assert summary.rank_ic == pytest.approx(1) and summary.spread_bps == pytest.approx(200)
    assert summary.directional_bps == pytest.approx(500 / 3)
    assert pd.read_csv(out / "periods.csv").period.tolist() == ["2025-01", "2025-02"]
    events = write(tmp_path / "events.csv", """
timestamp,score,direction,forward_return
2025-01-02 09:30,-1,-1,-0.01
2025-01-02 09:35,-3,-1,-0.03
2025-01-02 09:40,2,1,0.02
""")
    out = tmp_path / "ev"
    result = run_cli("evaluate", events, "--target", "factor", "--mode", "event_strength", "--output", out)
    assert result.returncode == 0, result.stderr
    info = json.loads(result.stdout)
    assert info["target"] == "factor" and info["mode"] == "event_strength" and info["events"] == 3
    assert pd.read_csv(out / "summary.csv").iloc[0].directional_bps == pytest.approx(200)


def test_factor_cli_validation_errors(tmp_path):
    samples = write(tmp_path / "factor.csv", "timestamp,score,forward_return\n2025-01-02,1,0.01\n")
    out = tmp_path / "out"
    message = _error(run_cli("evaluate", samples, "--target", "factor", "--output", out))
    assert "--mode" in message and "--target factor" in message
    message = _error(run_cli("evaluate", samples, "--target", "factor", "--mode", "cross_sectional", "--output", out))
    assert "symbol" in message and "--target factor" in message
    message = _error(run_cli("evaluate", tmp_path, "--target", "factor", "--mode", "time_series", "--output", out))
    assert "CSV" in message and "--target factor" in message
    message = _error(run_cli("evaluate", samples, "--mode", "time_series", "--labels", samples, "--output", out))
    assert "--labels" in message and "--target factor" in message
    message = _error(run_cli("evaluate", samples, "--target", "mini", "--mode", "time_series", "--output", out))
    assert "--mode" in message
    assert not out.exists()


def test_ideal_portfolio_python_api_reuses_mini_core():
    dates = pd.to_datetime(["2025-01-02", "2025-01-03", "2025-01-06"])
    weights = pd.DataFrame({"A": [1.0, 0.5, 0.0], "B": [0.0, 0.5, 0.0]}, index=dates)
    returns = pd.DataFrame({"A": [0.0, 0.02, -0.10], "B": [0.0, 0.03, 0.10]}, index=dates)
    result = strategy.evaluate_portfolio(weights, returns)
    row = result.metrics.iloc[0]
    assert row["name"] == "Ideal portfolio" and row["mode"] == "frictionless"
    assert row["total"] == pytest.approx(0.02)
    assert result.curves["nav"].tolist() == pytest.approx([1.0, 1.02, 1.02])

    eligible = pd.DataFrame({"A": [True, False, True], "B": [True, False, False]}, index=dates)
    levels = pd.DataFrame({"A": [1.0, 1.1, 1.21], "B": [2.0, 2.2, 2.42]}, index=dates)
    equal = strategy.evaluate_equal_weight(eligible, levels)
    assert equal.metrics.iloc[0]["total"] == pytest.approx(0.21)
    assert equal.curves["nav"].tolist() == pytest.approx([1.0, 1.1, 1.21])

    with pytest.raises(ValueError, match="资产列"):
        strategy.evaluate_portfolio(weights, returns.rename(columns={"B": "C"}))
    with pytest.raises(ValueError, match="布尔矩阵"):
        strategy.evaluate_equal_weight(eligible.astype(int).assign(A=[2, 0, 1]), levels)


def test_factor_receipt_tracks_original_bytes(tmp_path, monkeypatch):
    from hashlib import sha256
    from joseph_copilot import factor

    path = tmp_path / "factor.csv"
    raw = ("\ufefftimestamp,symbol,score,forward_return\r\n"
           "2025-01-02,000001,1,.01\r\n2025-01-02,1,2,.02\r\n"
           "2025-01-02,NA,3,.03\r\n2025-01-02,B,,.04\r\n").encode()
    path.write_bytes(raw)
    read = factor._read_samples

    def replace_after_parse(*args, **kwargs):
        result = read(*args, **kwargs)
        path.write_bytes(raw.replace(b".03", b"-.03"))
        return result

    monkeypatch.setattr(factor, "_read_samples", replace_after_parse)
    out = tmp_path / "result"
    factor.run_factor(path, "cross_sectional", out)
    receipt = json.loads((out / "run.json").read_text())
    assert receipt["input_sha256"] == sha256(raw).hexdigest()
    assert receipt["events"] == 3 and receipt["non_finite_dropped"] == 1
    assert pd.read_csv(out / "summary.csv").rank_ic.iloc[0] == pytest.approx(1)


@pytest.mark.parametrize(("mode", "csv_text", "hint"), [
    ("time_series", "timestamp,score,forward_return\nX,2025-01-02,1,.01", "CSV"),
    ("time_series", "timestamp,score,forward_return\n2025-01-02,1", "CSV"),
    ("time_series", "timestamp,score,score,forward_return\n2025-01-02,1,2,.01", "CSV"),
    ("time_series", "timestamp,symbol,score,forward_return\n2025-01-02,000001,1,.01\n2025-01-03,1,2,.02", "symbol"),
    ("event_strength", "timestamp,score,direction,forward_return\n2025-01-02,1,true,.01", "direction"),
    ("cross_sectional", "timestamp,symbol,score,forward_return\n2025-01-02,,1,.01", "symbol"),
])
def test_factor_rejects_ambiguous_csv(tmp_path, mode, csv_text, hint):
    source = write(tmp_path / "samples.csv", csv_text)
    out = tmp_path / "out"
    error = _error(run_cli("evaluate", source, "--mode", mode, "--output", out))
    assert hint in error and mode in error
    assert not out.exists()


@pytest.mark.parametrize("evaluate", [strategy.evaluate_portfolio, strategy.evaluate_equal_weight])
def test_asset_alignment_requires_unique_labels(evaluate):
    dates = pd.date_range("2025-01-02", periods=2)
    left = pd.DataFrame({"A": [1, 0], "B": [0, 0]}, index=dates)
    right = pd.DataFrame({"A": [1., 1.1], "B": [1., 1.2]}, index=dates)
    assert evaluate(left, right).curves.equals(evaluate(left, right[["B", "A"]]).curves)
    for a, b in ((["A", "A"], ["A"]), (["A"], ["A", "A"])):
        with pytest.raises(ValueError, match="资产列"):
            evaluate(left[a], right[b])


@pytest.mark.parametrize("message", ["Invalid ledger sequence or balance", "Other validation error"])
def test_mini_ledger_hint_only_for_matching_rejection(tmp_path, monkeypatch, capsys, message):
    from joseph_copilot import copilot, report

    def reject(source, output):
        raise ValueError(message)

    monkeypatch.setattr(report, "write_batch_report", reject)
    for name in ("manifest.json", "run.json"):
        write(tmp_path / name, "{}")
    out = tmp_path / "out"
    assert copilot.main(["evaluate", str(tmp_path), "--target", "mini", "--output", str(out)]) == 1
    error = json.loads(capsys.readouterr().err)["error"]
    assert error.startswith(message)
    if message.startswith("Invalid ledger"):
        assert "INIT" in error and "日报" in error and "--target mini" in error
    else:
        assert error == message
    assert not out.exists()


@pytest.mark.parametrize(("platform", "generation"), [
    ("win32", "unsupported"), ("linux", "unverified"), ("darwin", "unverified"),
])
def test_doctor_distinguishes_existing_batch_from_generation(monkeypatch, platform, generation):
    from types import SimpleNamespace
    from joseph_copilot import copilot

    monkeypatch.setattr(copilot, "sys", SimpleNamespace(platform=platform))
    info = copilot._doctor()
    assert info["free_path"] is True
    assert info["free_path_scope"] == "offline_evaluation_only"
    account = next(item for item in info["capabilities"] if item["capability"] == "funded_account")
    assert account["available"] is True and account["scope"] == "existing_batch_only"
    status = info["platform_capabilities"]
    assert status["platform"] == platform and status["batch_generation"] == generation
    if platform == "win32":
        assert "POSIX" in status["reason"] and "WSL" in status["reason"]


@pytest.mark.parametrize("installed", [False, True])
def test_doctor_distinguishes_mini_install_from_reader(monkeypatch, installed):
    from joseph_copilot import copilot

    monkeypatch.setattr(copilot, "_distribution_version", lambda name: "0.6.11" if installed else None)
    monkeypatch.setattr(copilot, "_module_available", lambda name: name != "joseph_mini.batch_results")
    info = copilot._doctor()
    capabilities = {item["capability"]: item for item in info["capabilities"]}
    assert capabilities["joseph-mini"]["installed"] is installed
    assert capabilities["funded_account"]["available"] is False
    assert info["free_path"] is False
    if not installed:
        assert info["platform_capabilities"]["batch_generation"] == "unavailable"
