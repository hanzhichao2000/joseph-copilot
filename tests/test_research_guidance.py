"""Public discovery and evidence boundaries, independent of host routing."""
from pathlib import Path
import re
import tomllib

import yaml


ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "skills/joseph-copilot/SKILL.md"
SKILL = MAIN.read_text(encoding="utf-8")
MATRIX, EXAMPLE = SKILL.split("## Capability matrix")[1].split("## ETF example")
EXAMPLE = EXAMPLE.split("## Resume across sessions")[0]


def test_first_view_reaches_installed_guidance():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    description = yaml.safe_load(SKILL.split("---", 2)[1])["description"]
    idea = "强势 ETF 可能继续上涨，但大盘转弱时想退出"
    for text in (readme, description, EXAMPLE):
        assert idea in text
    for anchor in ("capability-matrix", "etf-example"):
        assert f"skills/joseph-copilot/SKILL.md#{anchor}" in readme
        assert f"](#{anchor})" in SKILL.split("## Capability matrix")[0]


def test_matrix_matches_distribution_and_guides():
    package = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    files = package["tool"]["setuptools"]["data-files"]
    shipped = {path for paths in files.values() for path in paths}
    names = {Path(path).parent.name for path in shipped if path.endswith("/SKILL.md")}
    old, current = [line for line in MATRIX.splitlines() if line.startswith("| [")]
    assert set(re.findall(r"`(joseph-[a-z-]+)`", old)) == {"joseph-copilot", "joseph-robustness"}
    assert "66ba6578" in current and "joseph-batch-preflight" in names
    assert set(re.findall(r"`(joseph-[a-z-]+)`", current)) == names
    for link in re.findall(r"\]\(([^)]+)\)", MATRIX + EXAMPLE):
        if link.startswith("https://"):
            continue
        path, _, anchor = link.partition("#")
        target = (MAIN.parent / path).resolve() if path else MAIN
        assert target.relative_to(ROOT).as_posix() in shipped
        headings = re.findall(r"^#+ (.*)$", target.read_text(encoding="utf-8"), re.M)
        if anchor:
            assert anchor in {title.lower().replace(" ", "-") for title in headings}


def test_distinct_selection_and_exit_controls():
    selection, exit_rule = EXAMPLE.split("### 2.")
    for term in ("待确认假设", "t+1", "t+21", "基准", "平均超额回报 ≤ 0"):
        assert term in selection
    for term in ("现金", "再入场", "含费净值", "最大回撤 ≥ 无退出", "样本外", "同源证据"):
        assert term in exit_rule
    for term in ("native Windows", "Linux", "WSL", "unverified", "diagnose only",
                 "interpretation only", "run.json", "manifest.json"):
        assert term in MATRIX
