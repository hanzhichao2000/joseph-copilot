import ast
import os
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
    source = (Path(__file__).parent / name).read_text(encoding="utf-8")
    tree = ast.parse(source)
    assert not any(isinstance(node, ast.Constant) and isinstance(node.value, str)
                   and (".joseph/evidence" in node.value or node.value.endswith("_baselines.pkl"))
                   for node in ast.walk(tree))


def test_missing_list_fails_closed():
    with pytest.raises(ValueError):
        check({"README.md": "ok"})


def test_install_guide_is_public_and_linked():
    root = Path(__file__).resolve().parents[1]
    check({TERMS: "example-marker", "INSTALL.md": "Installation guide"})
    assert "INSTALL.md" in (root / "README.md").read_text(encoding="utf-8")
    assert "INSTALL.md" in (root / "skills/joseph-copilot/SKILL.md").read_text(encoding="utf-8")


@pytest.mark.skipif(os.name != "posix", reason="requires a POSIX shell")
def test_install_block_refuses_existing_slot(tmp_path):
    import os
    import subprocess

    guide = (Path(__file__).resolve().parents[1] / "INSTALL.md").read_text(encoding="utf-8")
    block = guide.split("## Create a candidate", 1)[1].split("```sh\n", 1)[1].split("\n```", 1)[0]
    slot = tmp_path / "copilot installs" / "v0.1.4-first"
    slot.mkdir(parents=True)
    sentinel = slot / "keep.txt"
    sentinel.write_text("user changes")
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    called = tmp_path / "python-called"
    fake_python = fake_bin / "python3"
    fake_python.write_text(f"#!/bin/sh\ntouch '{called}'\nexit 0\n")
    fake_python.chmod(0o755)
    result = subprocess.run(["sh", "-c", block], env={**os.environ, "HOME": str(tmp_path),
                            "PATH": f"{fake_bin}:{os.environ['PATH']}"}, capture_output=True, text=True)
    assert result.returncode != 0
    assert not called.exists()
    assert sentinel.read_text(encoding="utf-8") == "user changes"


@pytest.mark.skipif(os.name != "posix", reason="requires a POSIX shell")
def test_verification_block_stops_on_source_failure(tmp_path):
    import os
    import subprocess

    guide = (Path(__file__).resolve().parents[1] / "INSTALL.md").read_text(encoding="utf-8")
    block = guide.split("## Verify the candidate", 1)[1].split("```sh\n", 1)[1].split("\n```", 1)[0]
    calls = tmp_path / "calls"
    fake_python = tmp_path / "python"
    fake_python.write_text(f"#!/bin/sh\necho called >> '{calls}'\nexit 1\n")
    fake_python.chmod(0o755)
    result = subprocess.run(["sh", "-c", block], env={**os.environ, "COPILOT_PY": str(fake_python),
                            "COPILOT_SLOT": str(tmp_path)}, capture_output=True, text=True)
    assert result.returncode != 0
    assert calls.read_text(encoding="utf-8").splitlines() == ["called"]
    assert not (tmp_path / "doctor.json").exists()
