"""Opt-in comparison of two known WorkBuddy Skill locations."""

import stat
from hashlib import file_digest
from pathlib import Path

_FILES = {
    "joseph-copilot": ("SKILL.md", "data.md", "evaluation.md", "lesson.md"),
    "joseph-robustness": ("SKILL.md",),
    "joseph-batch-preflight": ("SKILL.md",),
}


def _safe(path, kind):
    entry = path.lstat()
    return kind(entry.st_mode) and not (
        getattr(entry, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _copy(root, name):
    base = root / ".workbuddy"
    folder = base / "skills" / name
    hashes, errors = {}, {}
    result = {"path": str(folder / "SKILL.md"), "sha256": hashes, "errors": errors}
    try:
        for directory in (base, folder.parent, folder):
            if not _safe(directory, stat.S_ISDIR):
                return dict(result, status="unsafe")
    except FileNotFoundError:
        return dict(result, status="missing")
    except OSError:
        return dict(result, status="unreadable")
    for filename in _FILES[name]:
        path = folder / filename
        try:
            if not _safe(path, stat.S_ISREG):
                errors[filename] = "unsafe"
                continue
            with path.open("rb") as stream:
                hashes[filename] = file_digest(stream, "sha256").hexdigest()
        except FileNotFoundError:
            errors[filename] = "incomplete"
        except OSError:
            errors[filename] = "unreadable"
    result["status"] = next((s for s in ("unsafe", "unreadable", "incomplete") if s in errors.values()), "ok")
    return result


def check_skills(project: Path, loaded: Path | None = None):
    """Record a host-reported path only as supplied. Never open that path directly."""
    project, home = project.absolute(), Path.home()
    skills, warnings = {}, []
    selection = None
    if loaded is not None:
        selection = {"source": "user_provided", "path": str(loaded.absolute()), "scope": "unknown", "sha256": None}
    for name in _FILES:
        copies = {"project": _copy(project, name), "user": _copy(home, name)}
        skills[name] = copies
        for scope, copy in copies.items():
            if copy["status"] not in ("ok", "missing"):
                warnings.append(f"{name} {scope} copy is {copy['status']}. Check the files before use.")
            if selection and Path(selection["path"]) == Path(copy["path"]):
                selection.update(scope="shared" if project == home else scope, sha256=copy["sha256"].get("SKILL.md"))
        first, second = copies["project"], copies["user"]
        both = project != home and all(c["status"] != "missing" for c in copies.values())
        if both and (first["status"] != "ok" or second["status"] != "ok"):
            copies["conflict"] = None
            warnings.append(f"{name} comparison incomplete. Verify both copies before switching.")
            continue
        copies["conflict"] = both and first["sha256"] != second["sha256"]
        if both:
            reason = "conflict" if copies["conflict"] else "duplicate"
            warnings.append(f"{name} {reason} in both locations. Select the intended copy in WorkBuddy, "
                            "restart and verify its path. Preserve existing files.")
    if not selection or not selection["sha256"]:
        warnings.append("Loaded Skill unverified. Check the source path in a fresh WorkBuddy session.")
    return {"skills": skills, "loaded": selection, "warnings": warnings}
