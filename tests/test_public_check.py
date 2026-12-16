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


def test_missing_list_fails_closed():
    with pytest.raises(ValueError):
        check({"README.md": "ok"})
