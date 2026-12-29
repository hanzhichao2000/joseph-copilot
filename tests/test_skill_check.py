import json
from hashlib import sha256
from pathlib import Path

import pytest

from joseph_copilot.skill_check import check_skills


@pytest.fixture
def project(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    return tmp_path / "project"


def _install(root, name="joseph-copilot"):
    directory = root / ".workbuddy" / "skills" / name
    directory.mkdir(parents=True)
    for source in (Path(__file__).parents[1] / "skills" / name).glob("*.md"):
        (directory / source.name).write_bytes(source.read_bytes())
    return directory / "SKILL.md"


def test_user_copy_differs_only_in_lesson_and_host_reports_it(project):
    current, old = _install(project), _install(Path.home())
    old.with_name("lesson.md").write_bytes(b"old lesson")
    info = check_skills(project, old)
    copies = info["skills"]["joseph-copilot"]
    assert copies["conflict"] and "conflict" in " ".join(info["warnings"])
    assert copies["project"]["status"] == copies["user"]["status"] == "ok"
    assert copies["project"]["path"] == str(current)
    assert copies["user"]["sha256"]["lesson.md"] == sha256(b"old lesson").hexdigest()
    assert info["loaded"] == {"scope": "user", "path": str(old), "source": "user_provided",
                              "sha256": sha256(old.read_bytes()).hexdigest()}
    assert "old lesson" not in json.dumps(info)
    assert old.with_name("lesson.md").read_bytes() == b"old lesson"


def test_identical_copies_do_not_imply_host_selection(project):
    for root in project, Path.home():
        _install(root, "joseph-robustness")
    info = check_skills(project)
    assert not info["skills"]["joseph-robustness"]["conflict"]
    assert info["skills"]["joseph-copilot"]["project"]["status"] == "missing"
    assert info["loaded"] is None
    assert any("both" in message for message in info["warnings"])


def test_unknown_host_path_is_never_read(project):
    outside = project / "SKILL.md"
    project.mkdir()
    outside.write_bytes(b"outside")
    info = check_skills(project, outside)
    assert info["loaded"]["scope"] == "unknown"
    assert info["loaded"]["sha256"] is None
    assert sha256(b"outside").hexdigest() not in json.dumps(info)
    assert not (project / ".workbuddy").exists()


def test_two_incomplete_copies_do_not_establish_equality(project):
    for root in project, Path.home():
        _install(root).with_name("lesson.md").unlink()
    info = check_skills(project)
    assert info["skills"]["joseph-copilot"]["conflict"] is None
    assert "duplicate" not in " ".join(info["warnings"])


def test_missing_and_unreadable_files(project, monkeypatch):
    path = _install(project)
    path.with_name("lesson.md").unlink()
    assert check_skills(project)["skills"]["joseph-copilot"]["project"]["status"] == "incomplete"
    original = Path.open

    def deny_one(file, *args, **kwargs):
        if file == path:
            raise PermissionError("private details")
        return original(file, *args, **kwargs)

    monkeypatch.setattr(Path, "open", deny_one)
    info = check_skills(project, path)
    assert info["skills"]["joseph-copilot"]["project"]["errors"]["SKILL.md"] == "unreadable"
    assert info["loaded"]["sha256"] is None and info["warnings"]
    assert "private details" not in json.dumps(info)


@pytest.mark.parametrize("directory", [False, True])
def test_link_is_not_followed(project, directory):
    outside = _install(Path.home())
    path = _install(project)
    link = path.parent if directory else path
    link.rename(link.with_name("original"))
    try:
        link.symlink_to(outside.parent if directory else outside, target_is_directory=directory)
    except OSError:
        pytest.skip("Symlinks unavailable")
    info = check_skills(project, path)
    assert info["skills"]["joseph-copilot"]["project"]["status"] == "unsafe"
    assert info["loaded"]["sha256"] is None


def test_home_as_project_is_one_location(project):
    loaded = _install(Path.home())
    info = check_skills(Path.home(), loaded)
    assert info["loaded"]["scope"] == "shared"
    assert not info["warnings"]


def test_doctor_checks_workbuddy_only_on_request(project, capsys):
    from joseph_copilot.copilot import main

    _install(project)
    loaded = _install(Path.home())
    loaded.write_text("another revision", encoding="utf-8")
    assert main(["doctor"]) == 0
    assert "workbuddy" not in json.loads(capsys.readouterr().out)
    assert main(["doctor", "--workbuddy-project", str(project), "--loaded-skill", str(loaded)]) == 0
    result = json.loads(capsys.readouterr().out)["workbuddy"]
    assert result["skills"]["joseph-copilot"]["conflict"]
    assert result["loaded"]["scope"] == "user"
    with pytest.raises(SystemExit) as error:
        main(["doctor", "--loaded-skill", str(loaded)])
    assert error.value.code == 2
