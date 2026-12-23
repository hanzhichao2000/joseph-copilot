import ast
import runpy
from pathlib import Path

import pytest

check = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/check_public.py"))["check"]
TERMS = "keywords/public-boundary.txt"


def test_allowed_text_and_exact_limits():
    check({TERMS: "# comment\nexample-marker", "README.md": "ok\n" * 400,
           "uv.lock": "ok\n" * 1200})


@pytest.mark.parametrize("files", [
    {"unlisted.txt": "ok"},
    {"README.md": "ok\n" * 400 + "extra"},
    {"uv.lock": "ok\n" * 1201},
    {"README.md": "EXAMPLE-MARKER"},
    {"README.md": "binary\x00data"},
    {TERMS: "README.md", "README.md": "clean"},
    {TERMS: "# comments only"},
])
def test_rejects_bad_snapshot(files):
    with pytest.raises(ValueError):
        check({TERMS: "example-marker", **files})


@pytest.mark.parametrize("name", ["test_evaluation_factor.py", "test_evaluation_strategy.py"])
def test_evaluation_tests_are_independent_of_external_evidence(name):
    source = (Path(__file__).parent / name).read_text()
    tree = ast.parse(source)
    assert not any(isinstance(node, ast.Constant) and isinstance(node.value, str)
                   and (".joseph/evidence" in node.value or node.value.endswith("_baselines.pkl"))
                   for node in ast.walk(tree))


def test_missing_list_fails_closed():
    with pytest.raises(ValueError):
        check({"README.md": "ok"})
