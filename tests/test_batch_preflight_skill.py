"""Check the shipped instructions against the installed Mini and DAL."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tomllib

import pytest
import yaml

from joseph_copilot.skill_check import check_skills


ROOT = Path(__file__).resolve().parents[1]
NAME = "joseph-batch-preflight"
SKILL = ROOT / "skills" / NAME / "SKILL.md"
TEXT = SKILL.read_text(encoding="utf-8")
EXAMPLE = TEXT.split("## Minimal offline check")[1].split("```sh\n")[1].split("\n```")[0]
CONFIG = EXAMPLE.split("<<'YAML'\n")[1].split("\nYAML")[0]


def test_preflight_discovery_and_distribution(tmp_path, monkeypatch):
    metadata = yaml.safe_load(TEXT.split("---", 2)[1])
    assert metadata["name"] == NAME and "--prepare-only" in metadata["description"]
    package = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    files = package["tool"]["setuptools"]["data-files"]
    assert files[f"share/joseph-copilot/skills/{NAME}"] == [SKILL.relative_to(ROOT).as_posix()]
    for page in ("SKILL.md", "data.md"):
        assert f"../{NAME}/SKILL.md" in (ROOT / "skills/joseph-copilot" / page).read_text(encoding="utf-8")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "home"))
    path = tmp_path / ".workbuddy/skills" / NAME / "SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_bytes(SKILL.read_bytes())
    report = check_skills(tmp_path, path)
    assert report["skills"][NAME]["project"]["status"] == "ok"
    assert report["loaded"]["scope"] == "project"


@pytest.mark.skipif(sys.platform == "win32", reason="Mini batch producer requires POSIX")
def test_documented_yaml_and_invalid_cli_combination(tmp_path):
    from joseph_mini.batch_config import read_config

    path = tmp_path / "batch.yaml"
    path.write_text(CONFIG, encoding="utf-8")
    config = read_config(path)
    assert config["strategies"][0]["klass"] == "FixtureStrategy"
    result = subprocess.run(
        [str(Path(sys.executable).with_name("joseph")), "batch", "--path-config", str(path),
         "--prepare-only", "--dir-output", "invalid"],
        cwd=tmp_path, text=True, capture_output=True)
    assert result.returncode != 0 and "--dir-output" in result.stderr
    assert not result.stdout and not (tmp_path / "invalid").exists()


@pytest.mark.skipif(not os.environ.get("MINI_FIXTURE"), reason="requires public Mini fixture checkout")
def test_public_fixture_prepares_and_replays(tmp_path):
    from joseph_mini.batch_results import read_results

    env = os.environ.copy()
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env["PATH"]
    run = subprocess.run(["bash"], input=EXAMPLE, cwd=tmp_path, env=env,
                         text=True, capture_output=True, timeout=60)
    assert run.returncode == 0, run.stderr
    report = json.loads((tmp_path / "prepared.json").read_text())
    assert report["status"] == "prepared" and report["deferred"] == []
    assert set(report["capabilities"]) == set(yaml.safe_load(CONFIG)["dal"]["sources"])
    assert "source" in (tmp_path / "cold.calls").read_text()
    assert not (tmp_path / "warm.calls").exists()
    result = read_results(tmp_path / "synthetic")
    assert result.instances["sample"].summary["fill_count"] > 0


@pytest.mark.skipif(sys.platform == "win32", reason="Mini batch producer requires POSIX")
def test_demand_and_lake_fragments_parse():
    from joseph_mini.batch_config import validate_batch_config

    dynamic, etf, lake = [yaml.safe_load(block.split("\n```")[0])
                          for block in TEXT.split("```yaml\n")[1:]]
    lake["dal"]["providers"]["lake_future_bar"]["pin"] = "a" * 64
    lake["dal"]["manifest"]["sha256"] = "b" * 64
    config = yaml.safe_load(CONFIG)
    config.update(lake)
    validate_batch_config({**config, **dynamic})
    config["dal"] = {"sources": {"spot-bar": ["daily"], "trading-calendar": ["calendar"]}}
    validate_batch_config({**config, **etf})
