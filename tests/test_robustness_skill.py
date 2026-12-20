"""Exercise the published synthetic example against the real offline CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]


def test_synthetic_example(tmp_path):
    skill = (ROOT / "skills/joseph-robustness/SKILL.md").read_text(encoding="utf-8")
    example = skill.split("## Local synthetic example", 1)[1].split("```sh\n", 1)[1].split("\n```", 1)[0]
    env = os.environ.copy()
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env["PATH"]
    result = subprocess.run(["bash", "-eu"], input=example, text=True, cwd=tmp_path,
                            env=env, capture_output=True)
    assert result.returncode == 0, result.stderr
    assert "Boundary-crossing label dates excluded:" in result.stdout
    early = pd.read_csv(tmp_path / "robustness-inputs/early-labels.csv")
    late = pd.read_csv(tmp_path / "robustness-inputs/late-labels.csv")
    assert early.exit.max() < "2025-04-14" <= late.date.min()
    assert early.exit.max() < late.entry.min()
    for name in ("early", "late"):
        output = tmp_path / f"robustness-{name}"
        info = json.loads((output / "run.json").read_text())
        assert set(info["models"]) == {"demo_trend", "demo_reversal"}
        metrics = pd.read_csv(output / "metrics.csv")
        coverage = pd.read_csv(output / "coverage.csv")
        assert set(metrics.model_id) == set(info["models"])
        assert (coverage.n_paired > 0).all()
        assert (output / "exclusions.csv").is_file()
