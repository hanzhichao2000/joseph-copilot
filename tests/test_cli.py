import json
import subprocess
import sys

CLI = [sys.executable, "-m", "joseph_copilot.copilot"]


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
    assert names == {"joseph-mini", "joseph-dal"}
    for item in info["optional"]:
        if not item["installed"]:
            assert "免费路径不受影响" in item["impact"]
            assert "install" in item
    assert "ih-" not in result.stdout
    assert "evidence" not in result.stdout
