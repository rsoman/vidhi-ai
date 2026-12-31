"""harness-move: one command moves a project to another harness version.

Each test copies the real project template into a temp folder, with GitHub's releases and the
health check of other versions replaced by fakes.
"""

import io
import shutil
import tomllib
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import name_default_image
from vidhi.adapters.github_cli import GhResult
from vidhi.cli.move import run
from vidhi.services.doctor import check_project

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules"
NOTES = {
    "0.1.0": "### Upgrade\nNothing.",
    "0.3.0": "### What changed\n- **Small fix.**\n\n### Upgrade\nAdd the caller file.",
    "0.4.0": (
        "### What changed\n"
        "- **Breaking: name your checks** (spec 035).\n  Add `required_checks`.\n\n"
        "  Upgrade: run the health check.\n"
        "- **Faster counts.** Text.\n\n  Upgrade: nothing to change.\n"
    ),
}


class Releases:
    """A fake `gh` that answers the list of releases."""

    def __init__(self, notes: dict[str, str] | None = None, error: str = "") -> None:
        self.notes = NOTES if notes is None else notes
        self.error = error

    def api(self, method: str, path: str, body: dict[str, Any] | None = None) -> GhResult:
        """The releases, newest first, plus a draft that must not count."""
        if self.error:
            return GhResult(False, None, None, self.error)
        data: list[dict[str, Any]] = []
        data += [{"tag_name": f"v{v}", "body": text} for v, text in self.notes.items()]
        data.append({"tag_name": "v9.0.0", "body": "", "draft": True})
        return GhResult(True, 200, data[::-1], "")


class Doctor:
    """A fake health check that remembers the version it was asked for."""

    def __init__(self, code: int = 0) -> None:
        self.code = code
        self.asked: list[str] = []

    def __call__(self, root: Path, version: str) -> tuple[int, str]:
        """Answer one health check."""
        self.asked.append(version)
        return self.code, f"health check of {version}"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project made from project-template/, on vidhi 0.3.0."""
    shutil.copytree(ROOT / "project-template", tmp_path, dirs_exist_ok=True)
    name_default_image(tmp_path)
    return tmp_path


def _move(
    root: Path,
    *args: str,
    answer: str = "y",
    gh: Releases | None = None,
    doctor: Doctor | None = None,
    running: str = "0.4.0",
    environ: dict[str, str] | None = None,
) -> tuple[int, str]:
    """Run harness-move in root; return its exit code and everything it printed."""
    out = io.StringIO()
    code = run(
        list(args),
        cwd=root,
        out=out,
        ask=lambda prompt: answer,
        gh=gh or Releases(),
        environ=environ or {},
        running=running,
        health_check=doctor or Doctor(),
    )
    return code, out.getvalue()


def _snapshot(root: Path) -> dict[str, bytes]:
    """Every file under root with its bytes, to prove what changed."""
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def _replace(path: Path, old: str, new: str) -> None:
    """Change one piece of a file, keeping its line endings."""
    text = path.read_bytes().decode("utf-8")
    assert old in text
    path.write_bytes(text.replace(old, new).encode("utf-8"))


@pytest.mark.spec013_AC1
def test_the_command_ships_as_its_own_entry_point() -> None:
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["scripts"]
    assert scripts["harness-move"] == "vidhi.cli.move:main"


@pytest.mark.spec013_AC1
def test_without_a_version_it_moves_to_the_version_that_runs(project: Path) -> None:
    code, _ = _move(project)
    assert code == 0
    assert check_project(project, generic_dir=RULES, running_version="0.4.0") == []


@pytest.mark.spec013_AC2
def test_only_the_versions_change_and_line_endings_stay(project: Path) -> None:
    for path in [p for p in project.rglob("*") if p.is_file()]:
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    before = _snapshot(project)
    code, _ = _move(project)
    assert code == 0
    after = _snapshot(project)
    changed = {name for name in before if before[name] != after[name]}
    assert ".claude/settings.json" in changed
    assert ".harness/project.toml" in changed
    for name in changed:
        old = before[name].replace(b'vidhi_version = "0.3.0"', b'vidhi_version = "0.4.0"')
        old = old.replace(b'"ref": "v0.3.0"', b'"ref": "v0.4.0"')
        old = old.replace(b".yml@v0.3.0", b".yml@v0.4.0")
        assert after[name] == old


@pytest.mark.spec013_AC2
def test_a_quoted_caller_line_moves_and_a_commented_one_stays(project: Path) -> None:
    caller = project / ".github" / "workflows" / "vidhi-test-guard.yml"
    line = "uses: rsoman/vidhi-ai/.github/workflows/test-guard.yml@v0.3.0"
    _replace(caller, line, f'uses: "{line[6:]}" # keep\n    # {line}')
    _move(project)
    text = caller.read_text("utf-8")
    assert f'uses: "{line[6:-5]}0.4.0" # keep' in text
    assert f"# {line}" in text


@pytest.mark.spec013_AC3
def test_it_shows_every_change_and_declining_writes_nothing(project: Path) -> None:
    before = _snapshot(project)
    code, out = _move(project, answer="n")
    assert code == 0
    assert "Today: 0.3.0" in out
    assert ".claude/settings.json" in out
    assert "v0.3.0 -> v0.4.0" in out
    assert ".harness/project.toml" in out
    assert "Nothing written." in out
    assert _snapshot(project) == before


@pytest.mark.spec013_AC4
def test_it_shows_what_the_releases_in_between_ask(project: Path) -> None:
    _, out = _move(project, answer="n")
    assert "Breaking: name your checks" in out
    assert "Add `required_checks`." in out
    assert "Upgrade: run the health check." in out
    assert "nothing to change" not in out
    assert "Add the caller file." not in out  # 0.3.0 is the version the project already has


@pytest.mark.spec013_AC4
def test_notes_with_no_upgrade_part_are_shown_whole(project: Path) -> None:
    notes = {"0.3.0": "", "0.4.0": "Plain words about this release."}
    _, out = _move(project, answer="n", gh=Releases(notes))
    assert "Plain words about this release." in out


@pytest.mark.spec013_AC5
def test_after_writing_it_checks_health_and_says_what_else_to_do(project: Path) -> None:
    doctor = Doctor()
    code, out = _move(project, doctor=doctor)
    assert code == 0
    assert doctor.asked == ["0.4.0"]
    assert "health check of 0.4.0" in out
    assert "every project on this computer" in out
    assert "VIDHI_VERSION" in out


@pytest.mark.spec013_AC5
def test_a_failing_health_check_gives_exit_code_1(project: Path) -> None:
    code, _ = _move(project, doctor=Doctor(code=1))
    assert code == 1


@pytest.mark.spec013_AC6
def test_places_that_disagree_are_named_and_brought_together(project: Path) -> None:
    _replace(project / ".claude" / "settings.json", '"v0.3.0"', '"main"')
    _replace(project / ".harness" / "project.toml", '"0.3.0"', '"0.1.0"')
    code, out = _move(project)
    assert code == 0
    assert "different versions" in out
    assert "main -> v0.4.0" in out
    assert "0.1.0 -> 0.4.0" in out
    assert check_project(project, generic_dir=RULES, running_version="0.4.0") == []


@pytest.mark.spec013_AC7
@pytest.mark.parametrize("asked", ["0.5.0", "9.0.0"])
def test_an_unreleased_version_is_refused(project: Path, asked: str) -> None:
    before = _snapshot(project)
    code, out = _move(project, asked)
    assert code == 2
    assert asked in out
    assert "latest released version is 0.4.0" in out
    assert _snapshot(project) == before


@pytest.mark.spec013_AC7
def test_a_word_that_is_not_a_version_is_refused(project: Path) -> None:
    code, out = _move(project, "newest")
    assert code == 2
    assert "newest" in out


@pytest.mark.spec013_AC7
@pytest.mark.parametrize("gh", [Releases(error="no network"), Releases({})])
def test_releases_that_cannot_be_read_stop_the_command(project: Path, gh: Releases) -> None:
    before = _snapshot(project)
    code, out = _move(project, gh=gh)
    assert code == 2
    assert "releases" in out
    assert _snapshot(project) == before


@pytest.mark.spec013_AC8
def test_moving_to_an_older_version_says_so_and_shows_what_is_lost(project: Path) -> None:
    doctor = Doctor()
    code, out = _move(project, "v0.1.0", doctor=doctor)
    assert code == 0
    assert "older" in out
    assert "Add the caller file." in out
    assert doctor.asked == ["0.1.0"]
    assert 'vidhi_version = "0.1.0"' in (project / ".harness/project.toml").read_text("utf-8")


@pytest.mark.spec013_AC9
def test_a_project_already_on_the_version_is_left_alone(project: Path) -> None:
    before = _snapshot(project)
    code, out = _move(project, "0.3.0")
    assert code == 0
    assert "already uses vidhi 0.3.0" in out
    assert _snapshot(project) == before


@pytest.mark.spec013_AC10
@pytest.mark.parametrize(
    ("name", "content"),
    [
        (".harness/project.toml", b"not = = toml"),
        (".harness/project.toml", b"[project]\nid = 'x'\n"),
        (".claude/settings.json", b"{broken"),
        (".claude/settings.json", b"{}"),
        (".claude/settings.json", b'{"extraKnownMarketplaces": {"vidhi": {"source": 1}}}'),
        (".github/workflows/vidhi-walkthrough.yml", b"\xff\xfe\x00"),
    ],
)
def test_a_place_that_cannot_be_read_stops_everything(
    project: Path, name: str, content: bytes
) -> None:
    (project / name).write_bytes(content)
    before = _snapshot(project)
    code, out = _move(project)
    assert code == 2
    assert name in out
    assert _snapshot(project) == before


@pytest.mark.spec013_AC10
def test_a_file_that_may_not_be_written_stops_everything(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("vidhi.services.move.os.access", lambda path, mode: path.suffix != ".toml")
    before = _snapshot(project)
    code, out = _move(project)
    assert code == 2
    assert "project.toml" in out
    assert _snapshot(project) == before


@pytest.mark.spec013_AC10
def test_a_write_that_fails_half_way_is_undone(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = _snapshot(project)
    real = Path.write_bytes

    def fail_on_toml(path: Path, data: bytes) -> int:
        """Refuse to write the new settings file."""
        if path.name == "project.toml":
            raise PermissionError("locked by another program")
        return real(path, data)

    monkeypatch.setattr(Path, "write_bytes", fail_on_toml)
    code, out = _move(project)
    assert code == 1
    assert "locked by another program" in out
    assert _snapshot(project) == before


@pytest.mark.spec013_AC11
def test_outside_a_harness_project_it_points_to_setup(tmp_path: Path) -> None:
    code, out = _move(tmp_path)
    assert code == 2
    assert "harness-init" in out
    assert list(tmp_path.iterdir()) == []


@pytest.mark.spec013_AC3
def test_a_team_run_may_not_move_the_project(project: Path) -> None:
    before = _snapshot(project)
    code, _ = _move(project, environ={"HARNESS_ROLE": "engineer"})
    assert code == 2
    assert _snapshot(project) == before


@pytest.mark.spec013_AC12
def test_the_health_check_points_to_the_command(project: Path) -> None:
    _replace(project / ".claude" / "settings.json", '"v0.3.0"', '"v0.1.0"')
    (problem,) = check_project(project, generic_dir=RULES, running_version="0.3.0")
    assert "harness-move" in problem


@pytest.mark.spec013_AC12
def test_the_guide_and_release_notes_point_to_the_command() -> None:
    guide = (ROOT / "docs" / "setup-guide.md").read_text("utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text("utf-8")
    assert "harness-move" in guide
    assert "change all of them together" not in guide
    assert "harness-move" in changelog.split("## 0.2.0")[0]
