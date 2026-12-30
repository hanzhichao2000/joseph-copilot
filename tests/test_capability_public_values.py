"""Public values must be approved independently of source and lock digests."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
FILES = ("README.md", "uv.lock", "pyproject.toml", "capability-matrix.json",
         "capability-sources/manifest.json", "capability-sources/public-values.json",
         "capability-sources/dal-capability-schemas.md",
         "capability-sources/mini-execution-capability.txt", "tools/capability_matrix.py")


def fixture(root):
    for name in FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((ROOT / name).read_bytes())


def cli(root, *args):
    return subprocess.run([sys.executable, "-I", str(root / "tools/capability_matrix.py"), *args],
                          capture_output=True, text=True)


def coherent_change(root, transform):
    source = root / "capability-sources/dal-capability-schemas.md"
    source.write_text(transform(source.read_text()))
    manifest_path = root / "capability-sources/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    entry = manifest["sources"][0]
    entry["sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest))


def outputs(root):
    return tuple((root / name).read_bytes() for name in ("README.md", "capability-matrix.json"))


def test_coherent_unknown_id_is_rejected_before_write(tmp_path):
    fixture(tmp_path)
    before = outputs(tmp_path)
    marker = "cobaltaccount48271"
    coherent_change(tmp_path, lambda s: s.replace("`corporate-action`", f"`{marker}`"))
    result = cli(tmp_path, "--write")
    assert result.returncode != 0
    assert marker not in result.stdout + result.stderr
    assert outputs(tmp_path) == before


def test_changed_policy_rejected_without_echo(tmp_path):
    fixture(tmp_path)
    before = outputs(tmp_path)
    policy = tmp_path / "capability-sources/public-values.json"
    data = json.loads(policy.read_text())
    data["dal_versions"]["cobaltaccount48271"] = ["1"]
    policy.write_text(json.dumps(data))
    result = cli(tmp_path, "--write")
    assert result.returncode != 0
    assert "cobaltaccount48271" not in result.stdout + result.stderr
    assert outputs(tmp_path) == before


@pytest.mark.parametrize("version", ["private-text", "1.1", "482710123", "1234567890"])
def test_unapproved_versions_rejected(tmp_path, version):
    fixture(tmp_path)
    before = outputs(tmp_path)
    coherent_change(tmp_path, lambda s: s.replace("| `corporate-action` | `1` |",
                                                   f"| `corporate-action` | `{version}` |"))
    result = cli(tmp_path, "--write")
    assert result.returncode != 0
    assert version not in result.stdout + result.stderr
    assert outputs(tmp_path) == before


def test_dotted_version_and_retired_ids(tmp_path):
    fixture(tmp_path)
    source = (tmp_path / "capability-sources/dal-capability-schemas.md").read_text()
    row = next(line for line in source.splitlines(keepends=True) if line.startswith("| `spot-bar-minute` |"))
    coherent_change(tmp_path, lambda s: s.replace(row, "").replace("| `corporate-action` | `1` |",
                                                                  "| `corporate-action` | `1.1` |"))
    before = outputs(tmp_path)
    assert cli(tmp_path, "--write").returncode != 0
    assert outputs(tmp_path) == before
    policy = tmp_path / "capability-sources/public-values.json"
    old_digest = hashlib.sha256(policy.read_bytes()).hexdigest()
    data = json.loads(policy.read_text())
    data["dal_versions"]["corporate-action"].append("1.1")
    policy.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    checker = tmp_path / "tools/capability_matrix.py"
    checker.write_text(checker.read_text().replace(old_digest, hashlib.sha256(policy.read_bytes()).hexdigest()))
    assert cli(tmp_path, "--write").returncode == 0
    rows = json.loads((tmp_path / "capability-matrix.json").read_text())["dal_registry"]
    assert len(rows) == 14
    assert {"id": "corporate-action", "schema_version": "1.1"} in rows
    assert "spot-bar-minute" not in {row["id"] for row in rows}


def test_named_version_is_bound_to_its_id(tmp_path):
    fixture(tmp_path)
    before = outputs(tmp_path)
    coherent_change(tmp_path, lambda s: s.replace("| `corporate-action` | `1` |",
                                                   "| `corporate-action` | `local-daily-v2` |"))
    assert cli(tmp_path, "--write").returncode != 0
    assert outputs(tmp_path) == before


def test_all_ids_can_be_retired(tmp_path):
    fixture(tmp_path)

    def remove_rows(text):
        start = "<!-- registry-directory:start -->"
        end = "<!-- registry-directory:end -->"
        prefix, rest = text.split(start)
        block, suffix = rest.split(end)
        header = "\n".join(block.strip("\n").split("\n")[:2])
        return prefix + start + "\n" + header + "\n" + end + suffix

    coherent_change(tmp_path, remove_rows)
    policy = tmp_path / "capability-sources/public-values.json"
    old_digest = hashlib.sha256(policy.read_bytes()).hexdigest()
    data = json.loads(policy.read_text())
    data["dal_versions"]["corporate-action"].append("1.1")
    policy.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    checker = tmp_path / "tools/capability_matrix.py"
    checker.write_text(checker.read_text().replace(old_digest, hashlib.sha256(policy.read_bytes()).hexdigest()))
    assert cli(tmp_path, "--write").returncode == 0
    assert json.loads((tmp_path / "capability-matrix.json").read_text())["dal_registry"] == []


def test_other_id_numeric_version_does_not_authorize_pair(tmp_path):
    fixture(tmp_path)
    before = outputs(tmp_path)
    coherent_change(tmp_path, lambda s: s.replace("| `corporate-action` | `1` |",
                                                   "| `corporate-action` | `2` |"))
    result = cli(tmp_path, "--write")
    assert result.returncode != 0
    assert outputs(tmp_path) == before


def _change_source_pairs(root, changes):
    manifest_path = root / "capability-sources/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    lock_path = root / "uv.lock"
    lock = lock_path.read_text()
    old_hash = hashlib.sha256(lock_path.read_bytes()).hexdigest()
    for entry in manifest["sources"]:
        if entry["name"] in changes:
            new_version, new_commit = changes[entry["name"]]
            lock = lock.replace(entry["version"], new_version).replace(entry["commit"], new_commit)
            entry["version"], entry["commit"] = new_version, new_commit
    manifest_path.write_text(json.dumps(manifest))
    lock_path.write_text(lock)
    config = root / "pyproject.toml"
    config.write_text(config.read_text().replace(old_hash, hashlib.sha256(lock_path.read_bytes()).hexdigest()))


@pytest.mark.parametrize("changes, marker", [
    ({"joseph-dal": ("0.4.482710123", "56d1c33d1999829338e1a5784f45e43d756a4989")}, "482710123"),
    ({"joseph-mini": ("0.6.482710123", "d51de9b4b5844528472ba8f9540e7f87d9899215")}, "482710123"),
    ({"joseph-dal": ("0.4.10", "1" * 40)}, "1" * 40),
    ({"joseph-mini": ("0.6.11", "2" * 40)}, "2" * 40),
    ({"joseph-dal": ("0.4.11", "1" * 40), "joseph-mini": ("0.6.12", "2" * 40)}, "0.4.11"),
])
def test_unapproved_source_pairs_fail_closed(tmp_path, changes, marker):
    fixture(tmp_path)
    before = outputs(tmp_path)
    _change_source_pairs(tmp_path, changes)
    result = cli(tmp_path, "--write")
    assert result.returncode != 0
    assert marker not in result.stdout + result.stderr
    assert outputs(tmp_path) == before


def test_reviewed_two_source_upgrade_with_policy_and_digest(tmp_path):
    fixture(tmp_path)
    before = outputs(tmp_path)
    changes = {"joseph-dal": ("0.4.11", "1" * 40), "joseph-mini": ("0.6.12", "2" * 40)}
    _change_source_pairs(tmp_path, changes)
    assert cli(tmp_path, "--write").returncode != 0
    assert outputs(tmp_path) == before
    policy = tmp_path / "capability-sources/public-values.json"
    old_digest = hashlib.sha256(policy.read_bytes()).hexdigest()
    data = json.loads(policy.read_text())
    for name, (version, commit) in changes.items():
        data["source_versions"][name].append({"version": version, "commit": commit})
    policy.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    checker = tmp_path / "tools/capability_matrix.py"
    checker.write_text(checker.read_text().replace(old_digest, hashlib.sha256(policy.read_bytes()).hexdigest()))
    assert cli(tmp_path, "--write").returncode == 0
    assert cli(tmp_path).returncode == 0


@pytest.mark.parametrize("versions", [["1", "1"], ["2", "1"]])
def test_reviewed_policy_rejects_duplicate_or_unsorted_versions(tmp_path, versions):
    fixture(tmp_path)
    before = outputs(tmp_path)
    policy = tmp_path / "capability-sources/public-values.json"
    previous = hashlib.sha256(policy.read_bytes()).hexdigest()
    data = json.loads(policy.read_text())
    data["dal_versions"]["corporate-action"] = versions
    policy.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    checker = tmp_path / "tools/capability_matrix.py"
    checker.write_text(checker.read_text().replace(previous, hashlib.sha256(policy.read_bytes()).hexdigest()))
    result = cli(tmp_path, "--write")
    assert result.returncode != 0
    assert outputs(tmp_path) == before
