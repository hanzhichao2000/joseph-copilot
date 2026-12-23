import json
import subprocess
import sys

from joseph_copilot.demo import synthetic_pair

CLI = [sys.executable, "-m", "joseph_copilot.copilot"]


def run_cli(*args):
    return subprocess.run([*CLI, *map(str, args)], capture_output=True, text=True)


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
    assert "合成" in (out / "report.html").read_text(encoding="utf-8")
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
    assert (out / "report.html").is_file()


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
        [sys.executable, "-c", code, "evaluate", str(batch), "--output", str(tmp_path / "out")],
        capture_output=True, text=True,
    )
    assert result.returncode == 1
    assert "joseph-mini" in result.stderr
    assert "git+https://github.com/hanzhichao2000/joseph-copilot.git" in result.stderr
    assert "joseph-copilot[mini]" not in result.stderr
    assert "evaluate --demo" in result.stderr
