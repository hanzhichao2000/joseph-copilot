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


def _matrix_module():
    import runpy

    return runpy.run_path(str(ROOT / "tools/capability_matrix.py"))


def _matrix_fixture(tmp_path):
    for name in ("README.md", "uv.lock", "pyproject.toml", "capability-matrix.json",
                 "capability-sources/manifest.json",
                 "capability-sources/public-values.json",
                 "capability-sources/dal-capability-schemas.md",
                 "capability-sources/mini-execution-capability.txt"):
        destination = tmp_path / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((ROOT / name).read_bytes())
    return tmp_path



def _approve_test_version(root):
    import hashlib

    policy = root / "capability-sources/public-values.json"
    old_digest = hashlib.sha256(policy.read_bytes()).hexdigest()
    data = json.loads(policy.read_text())
    data["dal_versions"]["corporate-action"].append("1.1")
    manifest = json.loads((root / "capability-sources/manifest.json").read_text())
    entry = manifest["sources"][0]
    pair = {key: entry[key] for key in ("version", "commit")}
    if pair not in data["source_versions"]["joseph-dal"]:
        data["source_versions"]["joseph-dal"].append(pair)
    policy.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    checker = root / "tools/capability_matrix.py"
    checker.parent.mkdir(parents=True, exist_ok=True)
    if not checker.exists():
        checker.write_bytes((ROOT / "tools/capability_matrix.py").read_bytes())
    checker.write_text(checker.read_text().replace(old_digest, hashlib.sha256(policy.read_bytes()).hexdigest()))


def test_locked_matrix_matches_sources_and_is_deterministic(tmp_path):
    import pytest

    matrix = _matrix_module()
    root = _matrix_fixture(tmp_path)
    data = matrix["collect"](root)
    assert len(data["dal_registry"]) == 15
    assert {"id": "spot-bar-minute", "schema_version": "1"} in data["dal_registry"]
    assert data["mini_preflight"]["execution_verification"] == "unknown"
    before = (root / "README.md").read_bytes()
    matrix["update"](root)
    matrix["update"](root, True)
    assert (root / "README.md").read_bytes() == before
    (root / "README.md").write_bytes(before.replace(b"| `spot-bar-minute` | `1` |\n", b""))
    with pytest.raises(ValueError):
        matrix["update"](root)
    matrix["update"](root, True)
    assert (root / "README.md").read_bytes() == before
    data_path = root / "capability-matrix.json"
    data_path.unlink()
    with pytest.raises(ValueError):
        matrix["update"](root)
    matrix["update"](root, True)
    assert json.loads(data_path.read_text()) == data
    matrix["update"](root)


def test_locked_matrix_rejects_wrong_versions_tampering_and_sensitive_input(tmp_path):
    import pytest

    matrix = _matrix_module()
    root = _matrix_fixture(tmp_path)
    paths = (root / "uv.lock", root / "capability-sources/dal-capability-schemas.md",
             root / "capability-sources/mini-execution-capability.txt")
    marker = b"sensitive-example-token"
    before = (root / "README.md").read_bytes(), (root / "capability-matrix.json").read_bytes()
    for path in paths:
        original = path.read_bytes()
        path.write_bytes(original.replace(b"0.4.10", b"0.4.99") if path == paths[0]
                         else original + marker)
        with pytest.raises(ValueError) as error:
            matrix["update"](root, True)
        assert marker.decode() not in str(error.value)
        assert ((root / "README.md").read_bytes(), (root / "capability-matrix.json").read_bytes()) == before
        path.write_bytes(original)
    missing = paths[1]
    original = missing.read_bytes()
    missing.unlink()
    with pytest.raises(OSError):
        matrix["update"](root, True)
    assert ((root / "README.md").read_bytes(), (root / "capability-matrix.json").read_bytes()) == before
    missing.write_bytes(original)
    path = root / "capability-matrix.json"
    changed = json.loads(before[1])
    changed["dal_registry"].pop()
    path.write_text(json.dumps(changed))
    with pytest.raises(ValueError):
        matrix["update"](root)
    path.write_bytes(before[1] + marker)
    with pytest.raises(ValueError) as error:
        matrix["update"](root)
    assert marker.decode() not in str(error.value)
    matrix["update"](root, True)
    assert path.read_bytes() == before[1]


def test_locked_matrix_needs_only_public_inputs(tmp_path):
    matrix = _matrix_module()
    root = _matrix_fixture(tmp_path)
    matrix["update"](root)
    assert sorted(p.name for p in root.iterdir()) == [
        "README.md", "capability-matrix.json", "capability-sources", "pyproject.toml", "uv.lock"]


def test_matrix_parses_every_registry_row_after_reviewed_digest_change(tmp_path):
    import hashlib
    import pytest

    matrix = _matrix_module()
    root = _matrix_fixture(tmp_path)
    path = root / "capability-sources/dal-capability-schemas.md"
    original = path.read_bytes()
    old = b"| `corporate-action` | `1` |"
    new = b"| `corporate-action` | `1.1` |"
    assert original.count(old) == 1
    manifest_path = root / "capability-sources/manifest.json"
    manifest = json.loads(manifest_path.read_text())

    def reviewed_input(content):
        path.write_bytes(content)
        manifest["sources"][0]["sha256"] = hashlib.sha256(content).hexdigest()
        manifest_path.write_text(json.dumps(manifest))

    reviewed_input(original.replace(old, new))
    with pytest.raises(ValueError):
        matrix["update"](root, True)
    _approve_test_version(root)
    import runpy
    matrix = runpy.run_path(str(root / "tools/capability_matrix.py"))
    data = matrix["collect"](root)
    assert len(data["dal_registry"]) == 15
    assert {"id": "corporate-action", "schema_version": "1.1"} in data["dal_registry"]
    matrix["update"](root, True)
    assert "| `corporate-action` | `1.1` |" in (root / "README.md").read_text()
    baseline = (root / "README.md").read_bytes(), (root / "capability-matrix.json").read_bytes()
    row = next(line for line in original.splitlines(keepends=True) if line.startswith(old))
    for broken in (original.replace(old, b"| `corporate-action` | `1+bad` |"),
                   original.replace(old, b"| `corporate-action` | `1..1` |"),
                   original.replace(row, row + row),
                   original.replace(row, b"unrecognized row\n"),
                   original.replace(row, row.rstrip() + b" extra\n"),
                   original.replace(b"| --- | --- | --- |", b"| --- | --- |")):
        reviewed_input(broken)
        with pytest.raises(ValueError):
            matrix["update"](root, True)
        assert ((root / "README.md").read_bytes(), (root / "capability-matrix.json").read_bytes()) == baseline


def test_matrix_resolves_root_once_but_rejects_internal_symlinks(tmp_path):
    import pytest

    matrix = _matrix_module()
    root = _matrix_fixture(tmp_path / "checkout")
    alias = tmp_path / "checkout-alias"
    alias.symlink_to(root, target_is_directory=True)
    matrix["update"](alias)
    original = (root / "README.md").read_bytes(), (root / "capability-matrix.json").read_bytes()
    for name in ("uv.lock", "pyproject.toml", "README.md", "capability-matrix.json",
                 "capability-sources/manifest.json",
                 "capability-sources/dal-capability-schemas.md"):
        path = root / name
        saved = path.read_bytes()
        path.unlink()
        outside = tmp_path / "outside"
        outside.write_bytes(saved)
        path.symlink_to(outside)
        with pytest.raises(ValueError):
            matrix["update"](alias, True)
        assert outside.read_bytes() == saved
        path.unlink()
        path.write_bytes(saved)
    assert ((root / "README.md").read_bytes(), (root / "capability-matrix.json").read_bytes()) == original
    directory = root / "capability-sources"
    moved = tmp_path / "outside-sources"
    directory.rename(moved)
    directory.symlink_to(moved, target_is_directory=True)
    with pytest.raises(ValueError):
        matrix["update"](alias, True)


def test_matrix_cli_reviewed_upgrade_and_rejections(tmp_path):
    import hashlib

    root = _matrix_fixture(tmp_path)
    (root / "tools").mkdir()
    (root / "tools/capability_matrix.py").write_bytes((ROOT / "tools/capability_matrix.py").read_bytes())
    manifest_path = root / "capability-sources/manifest.json"
    source_path = root / "capability-sources/dal-capability-schemas.md"
    config_path = root / "pyproject.toml"
    lock_path = root / "uv.lock"
    data_path = root / "capability-matrix.json"
    doc_path = root / "README.md"

    def cli(*args):
        return subprocess.run([sys.executable, "-I", str(root / "tools/capability_matrix.py"), *args],
                              capture_output=True, text=True)

    assert cli().returncode == 0
    original = doc_path.read_text()
    doc_path.write_text(original.replace("## Contributing", "Manual note stays.\n\n## Contributing"))
    source = source_path.read_text()
    row = next(line for line in source.splitlines(keepends=True) if line.startswith("| `spot-bar-minute` |"))
    source = source.replace(row, "").replace("| `corporate-action` | `1` |", "| `corporate-action` | `1.1` |")
    source_path.write_text(source)
    manifest = json.loads(manifest_path.read_text())
    entry = manifest["sources"][0]
    old_commit = entry["commit"]
    entry.update(version="0.4.11", commit="1" * 40,
                 sha256=hashlib.sha256(source_path.read_bytes()).hexdigest())
    manifest_path.write_text(json.dumps(manifest))
    lock = lock_path.read_text().replace("0.4.10", "0.4.11").replace(old_commit, "1" * 40)
    lock_path.write_text(lock)
    project = config_path.read_text().replace("0.4.10", "0.4.11")
    project = project.replace(hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
                              hashlib.sha256(lock_path.read_bytes()).hexdigest())
    config_path.write_text(project)
    assert cli().returncode != 0
    before = doc_path.read_bytes(), data_path.read_bytes()
    assert cli("--write").returncode != 0
    assert (doc_path.read_bytes(), data_path.read_bytes()) == before
    _approve_test_version(root)
    assert cli("--write").returncode == 0
    assert cli().returncode == 0
    data = json.loads(data_path.read_text())
    assert len(data["dal_registry"]) == 14
    assert {"id": "corporate-action", "schema_version": "1.1"} in data["dal_registry"]
    assert "spot-bar-minute" not in {row["id"] for row in data["dal_registry"]}
    assert "Manual note stays." in doc_path.read_text()
    baseline = doc_path.read_bytes(), data_path.read_bytes()
    valid_manifest = manifest_path.read_bytes()
    valid_project = config_path.read_bytes()
    valid_source = source_path.read_bytes()

    def rejected():
        result = cli("--write")
        assert result.returncode != 0
        assert "sensitive-example-token" not in result.stderr + result.stdout
        assert (doc_path.read_bytes(), data_path.read_bytes()) == baseline

    source_path.write_bytes(valid_source + b"sensitive-example-token")
    rejected()
    source_path.write_bytes(valid_source)
    config_path.write_bytes(valid_project.replace(b'lock_sha256 = "', b'lock_sha256 = "0'))
    rejected()
    config_path.write_bytes(valid_project)
    for field, value in (("input", "../sensitive-example-token"),
                         ("repository", "sensitive-example-token"),
                         ("commit", old_commit), ("version", "0.4.10")):
        invalid = json.loads(valid_manifest)
        invalid["sources"][0][field] = value
        manifest_path.write_text(json.dumps(invalid))
        rejected()
    invalid = json.loads(valid_manifest)
    invalid["sensitive-example-token"] = "value"
    manifest_path.write_text(json.dumps(invalid))
    rejected()
    manifest_path.write_text('{"format": 2, "format": 2, "sources": []}')
    rejected()
