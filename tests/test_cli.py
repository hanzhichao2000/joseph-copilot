import json
import subprocess
import sys
from pathlib import Path

from joseph_copilot import copilot

CLI = [sys.executable, "-m", "joseph_copilot.copilot"]


def test_evaluate_unreadable_input_explains_permission_and_free_path(tmp_path):
    signals = tmp_path / "private-signals.csv"
    signals.write_text("secret marker", encoding="utf-8")
    signals.chmod(0)
    output = tmp_path / "result"
    try:
        result = subprocess.run([*CLI, "evaluate", str(signals), "--output", str(output)],
                                capture_output=True, text=True)
    finally:
        signals.chmod(0o600)
    assert result.returncode == 1
    message = json.loads(result.stderr)["error"]
    assert "权限" in message
    assert "评估" in message
    assert "读取" in message
    assert "重试" in message
    assert "evaluate --demo" in message
    assert str(tmp_path) not in message
    assert "secret marker" not in result.stdout + result.stderr
    assert not output.exists()
    assert not result.stdout


def test_help():
    result = subprocess.run([*CLI, "--help"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "evaluate" in result.stdout


def test_doctor_reports_free_path_and_optional_capabilities():
    result = subprocess.run([*CLI, "doctor"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    info = json.loads(result.stdout)
    assert info["free_path"] is True
    names = {item["capability"] for item in info["optional"]}
    assert names == {"joseph-dal"}
    mini = next(item for item in info["capabilities"] if item["capability"] == "joseph-mini")
    assert mini["core"] is True and mini["installed"] is True and mini["version"]
    for item in info["optional"]:
        if not item["installed"]:
            assert "免费路径不受影响" in item["impact"]
            assert "install" in item
    assert "evidence" not in result.stdout


def test_doctor_install_commands_match_readme(monkeypatch):
    monkeypatch.setattr(copilot, "_distribution_version", lambda name: None)
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    for item in copilot._doctor()["optional"]:
        extra = item["capability"].removeprefix("joseph-")
        assert item["installed"] is False
        assert f'joseph-copilot[{extra}] @ git+https://' in item["install"]
        assert item["install"] in readme
    assert copilot._install_command("mini") in readme
    assert 'pip install "git+https://github.com/hanzhichao2000/joseph-copilot.git"' in copilot._install_command("mini")
    assert "[mini]" not in copilot._install_command("mini")


def test_doctor_when_all_installed(monkeypatch):
    monkeypatch.setattr(copilot, "_distribution_version", lambda name: "1.0")
    for item in copilot._doctor()["optional"]:
        assert item["installed"] is True
        assert "install" not in item and "impact" not in item


def test_doctor_does_not_print_environment_values(monkeypatch):
    marker = "synthetic-doctor-test-value"
    monkeypatch.setenv("API_TOKEN", marker)
    result = subprocess.run([*CLI, "doctor"], capture_output=True, text=True, check=True)
    assert marker not in result.stdout + result.stderr


def test_doctor_imports_no_optional_or_lazy_heavy_modules():
    code = ("import sys; from joseph_copilot.copilot import _doctor; _doctor(); "
            "forbidden = {'joseph_dal', 'joseph_mini.batch_results'}; "
            "loaded = forbidden & set(sys.modules); assert not loaded, loaded")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_incomplete_mini_batch_offers_diagnostics_without_guessing(tmp_path, capsys):
    batch = tmp_path / "private-directory"
    out = tmp_path / "result"
    for missing in ("目录", "run.json", "manifest.json"):
        if missing == "run.json":
            batch.mkdir()
        elif missing == "manifest.json":
            (batch / "run.json").write_text("{}", encoding="utf-8")
        assert copilot.main(["evaluate", str(batch), "--target", "mini", "--output", str(out)]) == 1
        error = json.loads(capsys.readouterr().err)["error"]
        assert missing in error and "--target mini" in error and "joseph-copilot doctor" in error
        assert "Windows" not in error and str(batch) not in error and not out.exists()


def test_batch_error_hints_separate_configuration_from_storage():
    hints = copilot._doctor()["platform_capabilities"]["batch_error_hints"]
    config = hints["runtime configuration failed"]
    assert "joseph-mini runtime-check" in config and "Secure shared file access unavailable" in config
    assert "绝对路径" in config and "joseph-mini.exe" in config
    assert "joseph-api" in config and "Windows" in config
    storage = hints["data access failed ... OSError"]
    assert "joseph-dal" in storage and "O_DIRECTORY" in storage and "权限" in storage
