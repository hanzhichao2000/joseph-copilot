"""Check or regenerate the public dependency projection without network access."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]
DATA = "capability-matrix.json"
DOC = "README.md"
START = "<!-- capability-matrix:start -->"
END = "<!-- capability-matrix:end -->"
MANIFEST = "capability-sources/manifest.json"
POLICY = "capability-sources/public-values.json"
POLICY_SHA256 = "4c8e91e8c20bfa435734ab0050206551bccf2b39618e32f2a115e587817df80b"
PUBLIC_SOURCES = {
    "joseph-dal": ("https://github.com/hanzhichao2000/joseph-dal.git",
                   "docs/provider-contracts/capability-schemas.md",
                   "capability-sources/dal-capability-schemas.md"),
    "joseph-mini": ("https://github.com/hanzhichao2000/joseph-mini.git",
                    "src/joseph_mini/trading/execution_capability.py",
                    "capability-sources/mini-execution-capability.txt"),
}


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("invalid input")
        result[key] = value
    return result



def read(root, name):
    relative = Path(name)
    if relative.is_absolute() or any(part in (".", "..") for part in relative.parts):
        raise ValueError("invalid input")
    path = root
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError("invalid input")
    return path.read_bytes()


def collect(root):
    return _collect(Path(root).resolve(strict=True))


def _collect(root):
    lock_bytes = read(root, "uv.lock")
    lock = tomllib.loads(lock_bytes.decode("utf-8"))
    lock_hash = hashlib.sha256(lock_bytes).hexdigest()
    config = tomllib.loads(read(root, "pyproject.toml").decode("utf-8"))
    if config.get("tool", {}).get("capability-matrix") != {
            "protocol": "1.0", "profile": "copilot-format-2", "lock_sha256": lock_hash}:
        raise ValueError("invalid input")
    manifest = json.loads(read(root, MANIFEST), object_pairs_hook=unique_keys)
    if (type(manifest) is not dict or set(manifest) != {"format", "sources"}
            or type(manifest["format"]) is not int or manifest["format"] != 2
            or type(manifest["sources"]) is not list or len(manifest["sources"]) != 2):
        raise ValueError("invalid input")
    policy_bytes = read(root, POLICY)
    if hashlib.sha256(policy_bytes).hexdigest() != POLICY_SHA256:
        raise ValueError("invalid input")
    policy = json.loads(policy_bytes, object_pairs_hook=unique_keys)
    if (type(policy) is not dict or set(policy) != {"format", "dal_versions", "source_versions"}
            or type(policy["format"]) is not int or policy["format"] != 3
            or type(policy["dal_versions"]) is not dict
            or type(policy["source_versions"]) is not dict
            or set(policy["source_versions"]) != set(PUBLIC_SOURCES)):
        raise ValueError("invalid input")
    for name, entries in policy["source_versions"].items():
        if (type(entries) is not list or not entries
                or any(type(item) is not dict or set(item) != {"version", "commit"}
                       or type(item["version"]) is not str or type(item["commit"]) is not str
                       for item in entries)):
            raise ValueError("invalid input")
    for name, versions in policy["dal_versions"].items():
        if (type(name) is not str or type(versions) is not list or not versions
                or any(type(version) is not str or not version for version in versions)
                or versions != sorted(set(versions))):
            raise ValueError("invalid input")
    if not policy["dal_versions"]:
        raise ValueError("invalid input")
    inputs = []
    for source, name in zip(manifest["sources"], PUBLIC_SOURCES):
        if (type(source) is not dict or set(source) != {
                "name", "version", "commit", "repository", "source_path", "input", "sha256"}
                or source["name"] != name
                or tuple(source[k] for k in ("repository", "source_path", "input")) != PUBLIC_SOURCES[name]
                or type(source["version"]) is not str
                or re.fullmatch(r"[0-9]+(?:\.[0-9]+){2}", source["version"]) is None
                or type(source["commit"]) is not str
                or re.fullmatch(r"[0-9a-f]{40}", source["commit"]) is None
                or type(source["sha256"]) is not str
                or re.fullmatch(r"[0-9a-f]{64}", source["sha256"]) is None):
            raise ValueError("invalid input")
        if {"version": source["version"], "commit": source["commit"]} not in policy["source_versions"][name]:
            raise ValueError("invalid input")
        matches = [p for p in lock["package"] if p.get("name") == name]
        git = f'{source["repository"]}?rev=v{source["version"]}#{source["commit"]}'
        if (len(matches) != 1 or matches[0].get("version") != source["version"]
                or matches[0].get("source", {}).get("git") != git):
            raise ValueError("invalid input")
        content = read(root, source["input"])
        if hashlib.sha256(content).hexdigest() != source["sha256"]:
            raise ValueError("invalid input")
        inputs.append(content.decode("utf-8"))
    text = inputs[0]
    start, end = "<!-- registry-directory:start -->", "<!-- registry-directory:end -->"
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError("invalid input")
    block = text.split(start)[1].split(end)[0]
    lines = block.strip("\n").split("\n")
    if lines[:2] != ["| Capability | Version | Fields and point-in-time rules |",
                     "| --- | --- | --- |"]:
        raise ValueError("invalid input")
    rows = []
    for line in lines[2:]:
        match = re.fullmatch(r"\| `([a-z0-9_-]+)` \| `([^`|\r\n]+)` \| ([^|\r\n]+) \|", line)
        if match is None or not match.group(3).strip():
            raise ValueError("invalid input")
        name, version = match.group(1), match.group(2)
        if version not in policy["dal_versions"].get(name, []):
            raise ValueError("invalid input")
        rows.append((name, version))
    if len({row[0] for row in rows}) != len(rows):
        raise ValueError("invalid input")
    return {
        "format": "2",
        "lock_sha256": lock_hash,
        "sources": manifest["sources"],
        "dal_registry": [{"id": name, "schema_version": version} for name, version in sorted(rows)],
        "mini_preflight": {"scope": "declared inputs and selected gateway",
                           "execution_verification": "unknown"},
        "provider_coverage": "unknown",
        "historical_visibility": "unknown",
    }


def render(data):
    lines = [START, "| DAL registry ID | Schema version |", "|---|---|"]
    for record in data["dal_registry"]:
        lines.append(f'| `{record["id"]}` | `{record["schema_version"]}` |')
    lines.extend([
        "", "DAL provider coverage and historical visibility: unknown.",
        "Mini checks declared inputs and the selected gateway before execution; "
        "execution verification remains unknown. Preflight does not prove a fill.",
        END,
    ])
    return "\n".join(lines)


def update(root, write=False):
    root = Path(root).resolve(strict=True)
    data = _collect(root)
    expected_data = (json.dumps(data, ensure_ascii=True, indent=2) + "\n").encode()
    original = read(root, DOC).decode("utf-8")
    if original.count(START) != 1 or original.count(END) != 1:
        raise ValueError("invalid document")
    before, rest = original.split(START)
    _, after = rest.split(END)
    expected_doc = (before + render(data) + after).encode()
    if (root / DATA).is_symlink():
        raise ValueError("invalid output")
    current_data = read(root, DATA) if (root / DATA).exists() else b""
    if expected_data != current_data or expected_doc != original.encode():
        if not write:
            raise ValueError("stale output")
        (root / DATA).write_bytes(expected_data)
        (root / DOC).write_bytes(expected_doc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="update generated outputs")
    args = parser.parse_args()
    try:
        update(ROOT, args.write)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, UnicodeError):
        raise SystemExit("Capability matrix check failed: invalid input or stale output.") from None


if __name__ == "__main__":
    main()
