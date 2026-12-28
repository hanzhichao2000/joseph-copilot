import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = [sys.executable, "-m", "joseph_copilot.copilot"]
TARGETS = ("paired", "factor", "portfolio", "mini")


def _help():
    return subprocess.run([*CLI, "evaluate", "--help"], capture_output=True, text=True, check=True).stdout


def _docs():
    return {
        name: (ROOT / path).read_text(encoding="utf-8")
        for name, path in {
            "readme": "README.md",
            "skill": "skills/joseph-copilot/SKILL.md",
            "evaluation": "skills/joseph-copilot/evaluation.md",
            "lesson": "skills/joseph-copilot/lesson.md",
        }.items()
    }


def test_doctor_capabilities_cover_three_layers():
    result = subprocess.run([*CLI, "doctor"], capture_output=True, text=True, check=True)
    info = json.loads(result.stdout)
    by_name = {item["capability"]: item for item in info["capabilities"]}
    assert {"paired_evaluation", "factor_evaluation", "ideal_portfolio",
            "funded_account", "joseph-mini"} <= set(by_name)
    assert by_name["factor_evaluation"]["modes"] == ["cross_sectional", "time_series", "event_strength"]
    assert by_name["ideal_portfolio"]["methods"] == ["weights", "equal_weight"]
    assert by_name["factor_evaluation"]["available"] is True
    assert by_name["ideal_portfolio"]["available"] is True
    assert by_name["funded_account"]["available"] is True
    assert "--target factor" in " ".join(by_name["factor_evaluation"]["operations"])
    assert "--mode" in " ".join(by_name["factor_evaluation"]["operations"])
    assert "--target portfolio" in " ".join(by_name["ideal_portfolio"]["operations"])
    assert "--target mini" in " ".join(by_name["funded_account"]["operations"])


def test_evaluate_help_lists_targets_modes_methods_and_layers():
    text = _help()
    for word in (*TARGETS, "cross_sectional", "time_series", "event_strength", "weights", "equal_weight"):
        assert word in text, word
    for option in ("--mode", "--method", "--returns", "--levels", "--target"):
        assert option in text, option
    for layer in ("layer 1", "layer 2", "layer 3"):
        assert layer in text


def test_docs_and_doctor_describe_the_same_entries():
    docs = _docs()
    for target in TARGETS:
        assert f"--target {target}" in docs["evaluation"], target
        assert f"--target {target}" in docs["readme"], target
        assert target in docs["skill"], target
    for token in ("cross_sectional", "time_series", "event_strength", "weights",
                  "equal_weight", "--mode", "--method", "--returns", "--levels", "--demo"):
        assert token in docs["evaluation"], token
        assert token in docs["readme"], token
    for layer in ("Layer 1", "Layer 2", "Layer 3"):
        assert layer in docs["evaluation"], layer
    for phrase in ("Factor", "Ideal portfolio", "Funded account"):
        assert phrase in docs["lesson"], phrase
    for target in ("factor", "portfolio", "mini"):
        assert f"--target {target}" in docs["lesson"], target


def test_demo_scope_stays_layer_one_only():
    docs = _docs()
    text = _help()
    assert "The synthetic --demo only covers layer 1 paired signals and labels." in text
    assert "only produces a synthetic layer 1 paired signal report" in docs["evaluation"]
    assert "verifies only the layer 1" in docs["skill"]
    assert "covers only layer 1" in docs["readme"]


def test_report_has_no_dead_factor_branch():
    source = (ROOT / "joseph_copilot/report.py").read_text(encoding="utf-8")
    assert "factor_evaluation" not in source
    assert "B　完整策略" not in source
    assert "完整策略" in source
