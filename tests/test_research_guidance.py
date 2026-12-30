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
    for term in ("待确认假设", "决策时已知", "事后标签", "基准", "平均超额回报 ≤ 0"):
        assert term in selection
    for term in ("现金", "再入场", "含费净值", "最大回撤 ≥ 无退出", "样本外", "同源证据"):
        assert term in exit_rule
    for term in ("native Windows", "Linux", "WSL", "unverified", "diagnose only",
                 "interpretation only", "run.json", "manifest.json"):
        assert term in MATRIX


def test_rotation_is_discoverable_and_commands_match():
    anchor = "skills/joseph-copilot/SKILL.md#four-etf-rotation"
    lesson = SKILL.split("## Four ETF rotation\n")[1].split("## Capability matrix")[0]
    review = "joseph-copilot evaluate <目录>/mini --target mini --output <新目录>"
    for page in ("README.md", "INSTALL.md"):
        guide = (ROOT / page).read_text(encoding="utf-8")
        assert guide.index(anchor) < guide.index("--demo")
        assert review in guide
    assert "四宽基趋势轮动" in yaml.safe_load(SKILL.split("---", 2)[1])["description"]
    assert SKILL.index("](#four-etf-rotation)") < SKILL.index("](lesson.md)")
    commands = re.findall(r"```text\n(.*?)\n```", lesson, re.S)
    assert commands == [review]
    for term in ("用户指定", "README.md", "实际参数", "锁定环境", "预检", "正式回放",
                 "原始 `manifest.json` 和运行配置", "区间和实例数", "逐日权益",
                 "最长回撤日数不能证明", "未恢复", "证据不足", "report.html", "不上传", "没有数据"):
        assert term in lesson
    assert "--demo" not in lesson


def test_first_lesson_stays_conceptual_without_data():
    data = MAIN.with_name("data.md").read_text(encoding="utf-8")
    link = "(SKILL.md#four-etf-rotation)"
    assert data.index(link) < data.index("joseph-batch-preflight")
    assert link in data.split("With no data,")[1].split("(lesson.md)")[0]
    lesson = SKILL.split("## Four ETF rotation")[1].split("## Capability matrix")[0]
    sections = [lesson, EXAMPLE]
    for page in ("README.md", "INSTALL.md"):
        sections.append((ROOT / page).read_text(encoding="utf-8").split("## Start with")[1].split("\n## ")[0])
    for section in sections:
        assert not re.search(r"\d{6}|\d+\s*(?:%|日|个交易日)|\d{4}[–-]\d{4}|--(?:variant|top|data)\b", section)


def test_install_self_check_is_opt_in_on_both_platforms():
    guide = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
    verify = guide.split("## Verify the candidate")[1].split("## Batch diagnostics")[0]
    for language, guard in (("sh", 'check_demo=no\nif [ "$check_demo" = yes ]'),
                            ("powershell", "$checkDemo = $false\nif ($checkDemo) {")):
        block = verify.split(f"```{language}\n")[1].split("```")[0]
        assert block.index("doctor.json") < block.index(guard) < block.index("evaluate --demo")
