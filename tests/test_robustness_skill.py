"""Exercise the published synthetic example against the real offline CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pandas as pd

from joseph_copilot.demo import synthetic_pair


ROOT = Path(__file__).resolve().parents[1]


def example_and_env():
    skill = (ROOT / "skills/joseph-robustness/SKILL.md").read_text(encoding="utf-8")
    example = skill.split("## Local synthetic example", 1)[1].split("```sh\n", 1)[1].split("\n```", 1)[0]
    env = os.environ.copy()
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env["PATH"]
    return example, env


def test_synthetic_example(tmp_path):
    example, env = example_and_env()
    result = subprocess.run(["bash"], input=example, text=True, cwd=tmp_path,
                            env=env, capture_output=True)
    assert result.returncode == 0, result.stderr
    assert "Boundary-crossing label dates excluded:" in result.stdout
    split = next(line.partition(":")[2].strip() for line in result.stdout.splitlines()
                 if line.startswith("Declared split date:"))
    reference = next(line.partition(":")[2].strip() for line in result.stdout.splitlines()
                     if line.startswith("Reference model:"))
    expected_models = set(synthetic_pair()[0].model_id.unique())
    assert reference in expected_models
    early = pd.read_csv(tmp_path / "robustness-inputs/early-labels.csv")
    late = pd.read_csv(tmp_path / "robustness-inputs/late-labels.csv")
    assert early.exit.max() < split <= late.date.min()
    assert early.exit.max() < late.entry.min()
    for name in ("early", "late"):
        output = tmp_path / f"robustness-{name}"
        info = json.loads((output / "run.json").read_text())
        assert set(info["models"]) == expected_models
        metrics = pd.read_csv(output / "metrics.csv")
        coverage = pd.read_csv(output / "coverage.csv")
        assert set(metrics.model_id) == set(info["models"])
        assert (coverage.n_paired > 0).all()
        assert (output / "exclusions.csv").is_file()


def test_example_stops_on_empty_fixture(tmp_path):
    example, env = example_and_env()
    snippet = example.split("python - <<'PY'\n", 1)[1].split("\nPY", 1)[0]
    stub = tmp_path / "stub"
    (stub / "joseph_copilot").mkdir(parents=True)
    (stub / "joseph_copilot" / "__init__.py").write_text("")
    (stub / "joseph_copilot" / "demo.py").write_text(
        "import pandas as pd\n"
        "def synthetic_pair():\n"
        "    return pd.DataFrame(), pd.DataFrame()\n")
    env["PYTHONPATH"] = str(stub) + os.pathsep + env.get("PYTHONPATH", "")
    result = subprocess.run([sys.executable, "-c", snippet], text=True, cwd=tmp_path,
                            env=env, capture_output=True)
    assert result.returncode != 0
    assert "no observations" in result.stderr
    assert not (tmp_path / "robustness-inputs").exists()


def log_cli_calls(tmp_path, env):
    wrapper = tmp_path / "bin"
    wrapper.mkdir()
    cli = wrapper / "joseph-copilot"
    cli.write_text('#!/bin/sh\nprintf "%s\\n" "$1" >> "$CALL_LOG"\nexec "$REAL_CLI" "$@"\n')
    cli.chmod(0o755)
    env["REAL_CLI"] = str(Path(sys.executable).parent / "joseph-copilot")
    env["CALL_LOG"] = str(tmp_path / "calls")
    env["PATH"] = str(wrapper) + os.pathsep + env["PATH"]
    return tmp_path / "calls"


def test_example_stops_on_stale_inputs(tmp_path):
    example, env = example_and_env()
    calls = log_cli_calls(tmp_path, env)
    stale = tmp_path / "robustness-inputs"
    stale.mkdir()
    sentinel = stale / "early-signals.csv"
    sentinel.write_text("stale input\n")
    result = subprocess.run(["bash"], input=example, text=True, cwd=tmp_path,
                            env=env, capture_output=True)
    assert result.returncode != 0
    assert calls.read_text().splitlines() == ["doctor"]
    assert sentinel.read_text() == "stale input\n"
    assert not (tmp_path / "robustness-early").exists()
    assert not (tmp_path / "robustness-late").exists()


def test_example_stops_on_first_output_collision(tmp_path):
    example, env = example_and_env()
    calls = log_cli_calls(tmp_path, env)
    output = tmp_path / "robustness-early"
    output.mkdir()
    sentinel = output / "sentinel"
    sentinel.write_text("preserve\n")
    result = subprocess.run(["bash"], input=example, text=True, cwd=tmp_path,
                            env=env, capture_output=True)
    assert result.returncode != 0
    assert calls.read_text().splitlines() == ["doctor", "evaluate"]
    assert sentinel.read_text() == "preserve\n"
    assert list(output.iterdir()) == [sentinel]
    assert not (tmp_path / "robustness-late").exists()


def test_doctor_failure_does_not_exit_calling_shell(tmp_path):
    example, env = example_and_env()
    wrapper = tmp_path / "bin"
    wrapper.mkdir()
    cli = wrapper / "joseph-copilot"
    cli.write_text("#!/bin/sh\nexit 2\n")
    cli.chmod(0o755)
    env["PATH"] = str(wrapper) + os.pathsep + env["PATH"]
    result = subprocess.run(["bash"], input=example + '\nprintf "continued:%s\\n" "$?"\n',
                            text=True, cwd=tmp_path, env=env, capture_output=True)
    assert result.returncode == 0
    assert "continued:2" in result.stdout
    assert not (tmp_path / "robustness-inputs").exists()
