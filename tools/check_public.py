"""Check the indexed Git snapshot using only the Python standard library."""

import subprocess

TERMS = "keywords/public-boundary.txt"
ALLOWED = frozenset("""
.github/workflows/ci.yml
.gitignore
.pre-commit-config.yaml
capability-matrix.json
capability-sources/dal-capability-schemas.md
capability-sources/manifest.json
capability-sources/public-values.json
capability-sources/mini-execution-capability.txt
LICENSE
INSTALL.md
README.md
joseph_copilot/__init__.py
joseph_copilot/charts.py
joseph_copilot/copilot.py
joseph_copilot/demo.py
joseph_copilot/factor.py
joseph_copilot/generic.py
joseph_copilot/metrics.py
joseph_copilot/report.py
joseph_copilot/signal_report.py
joseph_copilot/skill_check.py
joseph_copilot/strategy.py
keywords/public-boundary.txt
pyproject.toml
skills/joseph-copilot/SKILL.md
skills/joseph-copilot/lesson.md
skills/joseph-copilot/evaluation.md
skills/joseph-copilot/data.md
skills/joseph-robustness/SKILL.md
skills/joseph-batch-preflight/SKILL.md
tests/test_batch_preflight_skill.py
tests/test_robustness_skill.py
tests/test_capability_docs.py
tests/test_capability_public_values.py
tests/test_cli_layers.py
tests/test_cli.py
tests/test_evaluate.py
tests/test_evaluation_factor.py
tests/test_evaluation_strategy.py
tests/test_generic.py
tests/test_imports.py
tests/test_public_check.py
tests/test_research_guidance.py
tests/test_report_charts.py
tests/test_skill_check.py
tools/check_public.py
tools/capability_matrix.py
uv.lock
""".split())


def check(files):
    if files.keys() - ALLOWED:
        raise ValueError("Unlisted path in Git index")
    terms = [line.strip().casefold() for line in files.get(TERMS, "").splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    if not terms:
        raise ValueError("Missing or empty keyword list")
    for path, text in files.items():
        limit = 1200 if path == "uv.lock" else 400
        if len(text.splitlines()) > limit:
            raise ValueError(f"{path} exceeds {limit} lines")
        if "\x00" in text:
            raise ValueError(f"{path} contains binary data")
        # Only the declarations themselves may contain the listed literals.
        if path == TERMS:
            text = "\n".join(line for line in text.splitlines() if line.lstrip().startswith("#"))
        content = (path + "\n" + text).casefold()
        if any(term in content for term in terms):
            raise ValueError(f"Keyword match in {path}")


def snapshot():
    files = {}
    for row in subprocess.check_output(["git", "ls-files", "--stage", "-z"]).split(b"\0"):
        if not row:
            continue
        header, path = row.split(b"\t", 1)
        mode, oid, stage = header.split()
        if mode not in (b"100644", b"100755") or stage != b"0":
            raise ValueError("Only regular, merged files are allowed")
        files[path.decode()] = subprocess.check_output(["git", "cat-file", "blob", oid]).decode()
    return files


if __name__ == "__main__":
    try:
        check(snapshot())
    except UnicodeError:
        raise SystemExit("Only UTF-8 text files are allowed") from None
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
