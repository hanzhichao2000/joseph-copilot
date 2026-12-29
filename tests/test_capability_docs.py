import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = [sys.executable, "-m", "joseph_copilot.copilot"]
TARGETS = ("paired", "factor", "mini")


def _run(*args):
    return subprocess.run([*CLI, *args], capture_output=True, text=True, check=True).stdout


def test_doctor_capabilities_cover_three_layers():
    info = json.loads(_run("doctor"))
    by_name = {item["capability"]: item for item in info["capabilities"]}
    assert {"paired_evaluation", "factor_evaluation", "ideal_portfolio", "funded_account"} <= set(by_name)
    assert by_name["factor_evaluation"]["modes"] == ["cross_sectional", "time_series", "event_strength"]
    assert by_name["ideal_portfolio"]["methods"] == ["weights", "equal_weight"]
    for name in ("factor_evaluation", "ideal_portfolio", "funded_account"):
        assert by_name[name]["available"] is True
    assert "--target factor" in " ".join(by_name["factor_evaluation"]["operations"])
    assert "--mode" in " ".join(by_name["factor_evaluation"]["operations"])
    assert "evaluate_portfolio" in " ".join(by_name["ideal_portfolio"]["operations"])
    assert "evaluate_equal_weight" in " ".join(by_name["ideal_portfolio"]["operations"])
    assert "--target mini" in " ".join(by_name["funded_account"]["operations"])


def test_help_and_docs_describe_the_same_entries():
    help_text = " ".join(_run("evaluate", "--help").split())
    docs = {
        name: (ROOT / path).read_text(encoding="utf-8")
        for name, path in {
            "readme": "README.md",
            "skill": "skills/joseph-copilot/SKILL.md",
            "evaluation": "skills/joseph-copilot/evaluation.md",
            "lesson": "skills/joseph-copilot/lesson.md",
        }.items()
    }
    for word in (*TARGETS, "cross_sectional", "time_series", "event_strength", "--mode", "Layer 2"):
        assert word in help_text, word
    for target in TARGETS:
        assert f"--target {target}" in docs["evaluation"], target
        assert f"--target {target}" in docs["readme"], target
        assert target in docs["skill"], target
    for token in ("cross_sectional", "time_series", "event_strength", "--mode", "--demo"):
        assert token in docs["evaluation"] and token in docs["readme"], token
    for layer in ("Layer 1", "Layer 2", "Layer 3"):
        assert layer in docs["evaluation"], layer
    for api in ("evaluate_portfolio", "evaluate_equal_weight"):
        for name in ("evaluation", "readme", "skill"):
            assert api in docs[name], (api, name)
        assert api in help_text, api
    assert "evaluate_portfolio" in docs["lesson"]
    assert "joseph_mini.experimental.analytics" in docs["evaluation"]
    for phrase in ("Factor", "Ideal portfolio", "Funded account"):
        assert phrase in docs["lesson"], phrase
    assert "--target factor" in docs["lesson"] and "--target mini" in docs["lesson"]
    assert "The synthetic --demo only covers layer 1 paired signals and labels." in help_text
    assert "only produces a synthetic layer 1 paired signal report" in docs["evaluation"]
    assert "covers only layer 1" in docs["readme"]


def test_lesson_distinguishes_market_inputs_and_execution():
    lesson = (ROOT / "skills/joseph-copilot/lesson.md").read_text(encoding="utf-8")
    guide, steps = lesson.split("## Run the five notebooks")
    inputs = " ".join(guide.split("## Prepare a workspace")[0].split())
    assert "all five GEM Classic notebooks run offline on synthetic data" in inputs
    assert "GEM_CLASSIC_PARQUET" in inputs and "GEM_CLASSIC_MANIFEST" in inputs
    assert "local CNE data" in inputs

    for market, timing, anchor in (
        ("GEM Classic", "next session open (`next_open`)", "02–05"),
        ("China ETF", "next session close (`next_close`)", "01"),
    ):
        paragraph = steps.partition(f"**{market}**")[2].partition("\n\n")[0]
        assert timing in " ".join(paragraph.split()) and anchor in paragraph
    assert "trace its next-close fill" not in steps


def test_report_has_no_dead_factor_branch():
    source = (ROOT / "joseph_copilot/report.py").read_text(encoding="utf-8")
    assert "factor_evaluation" not in source
    assert "B　完整策略" not in source
    assert "完整策略" in source
