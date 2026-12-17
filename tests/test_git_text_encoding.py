"""Git output is read the same on every platform (issue #75).

Git writes file names and file contents as bytes, usually UTF-8. Reading them with the computer's
own code page garbles accented names on Windows, and reading them as strict UTF-8 crashes on a file
saved in another encoding.
"""

import io
import sys
from pathlib import Path

import pytest

from tests.conftest import git
from vidhi.cli import ac_coverage as coverage_command
from vidhi.cli import test_guard as guard_command
from vidhi.core.project import load_project
from vidhi.services.ac_coverage import approved_criteria
from vidhi.services.fix_loop import check_regression
from vidhi.services.red_check import changed_test_files
from vidhi.services.test_guard import check_tests

# "cafe" with an e-acute saved as Latin-1: one byte (0xE9) that is not valid UTF-8 on its own.
LATIN1 = b"# caf\xe9\n"


def _commit(repo: Path, message: str) -> str:
    """Commit every change in repo and return the new commit id."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def _guard(repo: Path, before: bytes, after: bytes, name: str = "test_a.py") -> tuple[bool, str]:
    """Freeze a test file holding before, change it to after, and return the guard's verdict."""
    # Keep git from converting line endings, so each commit holds exactly these bytes.
    git(repo, "config", "core.autocrlf", "false")
    target = repo / "backend" / "tests" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(before)
    freeze = _commit(repo, "Red: AC1")
    target.write_bytes(after)
    head = _commit(repo, "Implement AC1")
    result = check_tests(repo, load_project(repo), freeze=freeze, head=head, allowed=False)
    return result.passed, result.message


def test_lines_appended_to_an_accented_frozen_test_pass(git_repo: Path) -> None:
    """The case from the bug report: an accented name must be read, not crash the guard."""
    passed, _ = _guard(git_repo, b"a = 1\n", b"a = 1\nb = 2\n", name="é.py")
    assert passed


def test_lines_appended_to_a_frozen_test_that_is_not_utf8_pass(git_repo: Path) -> None:
    """A frozen file in another encoding is still compared, so appended lines are allowed."""
    passed, _ = _guard(git_repo, LATIN1, LATIN1 + b"b = 2\n")
    assert passed


def test_a_changed_byte_that_is_not_utf8_is_caught(git_repo: Path) -> None:
    """Two files that differ only in a byte that is not UTF-8 must not read as equal."""
    # Replacing bad bytes with one placeholder would make these two versions look the same.
    passed, message = _guard(git_repo, LATIN1, b"# caf\xe8\nb = 2\n")
    assert not passed
    assert "test_a.py" in message


def test_a_frozen_test_whose_line_endings_changed_is_caught(git_repo: Path) -> None:
    """Line endings are part of the frozen content, so changing them is a change."""
    passed, _ = _guard(git_repo, b"a = 1\r\n", b"a = 1\nb = 2\n")
    assert not passed


def test_the_red_check_finds_an_accented_test_file(git_repo: Path) -> None:
    """An accented test file must be listed, or the red check would not judge it."""
    base = _commit(git_repo, "base")
    (git_repo / "tests").mkdir()
    (git_repo / "tests" / "test_é.py").write_text("x = 1\n", encoding="utf-8")
    _commit(git_repo, "Red: AC1")
    assert changed_test_files(git_repo, base) == [("tests/test_é.py", "A")]


def test_a_regression_test_that_is_not_utf8_is_copied_byte_for_byte(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """The test copied into the old commit must be exactly the one in the fix commit."""
    tmp_path = tmp_path_factory.mktemp("seen")
    git(git_repo, "config", "core.autocrlf", "false")
    settings = git_repo / ".harness" / "project.toml"
    head = settings.read_text(encoding="utf-8").split("[caps]")[0]
    command = Path(sys.executable).as_posix()
    settings.write_text(
        f'{head}[[runners]]\nprefix = "pkg/"\ncwd = "pkg"\ncommand = ["{command}", "{{path}}"]\n',
        encoding="utf-8",
    )
    (git_repo / "pkg").mkdir()
    (git_repo / "pkg" / "value.py").write_text("VALUE = 1\n", encoding="utf-8")
    _commit(git_repo, "base")
    (git_repo / "pkg" / "value.py").write_text("VALUE = 2\n", encoding="utf-8")
    # Each run saves the bytes of the test file it ran. The first run is the copy made for the
    # commit before the fix, so its saved bytes show whether the copy changed them.
    seen = tmp_path / "seen"
    source = (
        b"# -*- coding: latin-1 -*-\n# caf\xe9\n"
        + b"from pathlib import Path\nfrom value import VALUE\n"
        + f"seen = Path({seen.as_posix()!r})\n".encode()
        + b"if not seen.exists():\n    seen.write_bytes(Path(__file__).read_bytes())\n"
        + b"assert VALUE == 2\n"
    )
    (git_repo / "pkg" / "check.py").write_bytes(source)
    fix = _commit(git_repo, "Fix")
    result = check_regression(
        git_repo, load_project(git_repo), fix_sha=fix, test_path="pkg/check.py"
    )
    assert result.passed, result.message
    assert seen.read_bytes() == source


def test_the_guard_reports_a_name_the_console_cannot_print(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The verdict is still printed when the console has no letters for a file name."""
    # A Windows console or pipe often uses cp1252, which has no Cyrillic letters.
    name = "\u0442\u0435\u0441\u0442.py"
    target = git_repo / "backend" / "tests" / name
    target.parent.mkdir(parents=True)
    target.write_text("a = 1\n", encoding="utf-8")
    freeze = _commit(git_repo, "Red: AC1")
    target.write_text("a = 2\n", encoding="utf-8")
    _commit(git_repo, "Implement AC1")
    console = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", console)
    monkeypatch.setattr(sys, "argv", ["harness-test-guard", "--freeze", freeze])
    monkeypatch.chdir(git_repo)
    with pytest.raises(SystemExit) as stopped:
        guard_command.main()
    console.flush()
    assert stopped.value.code == 1
    assert b"Frozen tests changed or deleted" in console.buffer.getvalue()


def test_the_coverage_check_reports_a_name_the_console_cannot_print(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The coverage verdict names feature files, so it too must survive a small code page."""
    spec = git_repo / "specs" / "001-a.md"
    spec.parent.mkdir()
    spec.write_text("## Acceptance criteria\n\n- **AC1** it works.\n", encoding="utf-8")
    feature = git_repo / "backend" / "tests" / "\u0442\u0435\u0441\u0442.feature"
    feature.parent.mkdir(parents=True)
    feature.write_text("@spec-001\nFeature: a\n\n  @AC9\n  Scenario: b\n", encoding="utf-8")
    _commit(git_repo, "Scenarios: AC1")
    console = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", console)
    monkeypatch.setattr(sys, "argv", ["harness-ac-coverage", "--spec", "specs/001-a.md"])
    monkeypatch.chdir(git_repo)
    with pytest.raises(SystemExit) as stopped:
        coverage_command.main()
    console.flush()
    assert stopped.value.code == 1
    assert b".feature" in console.buffer.getvalue()


def test_an_approved_spec_that_is_not_utf8_can_be_quoted_in_a_comment(git_repo: Path) -> None:
    """Criteria text goes into a PR comment, which must be valid UTF-8 to be posted."""
    spec = git_repo / "specs" / "001-a.md"
    spec.parent.mkdir()
    spec.write_bytes(b"## Acceptance criteria\n\n- **AC1** caf\xe9.\n")
    base = _commit(git_repo, "base")
    criteria = approved_criteria(git_repo, base, "specs/001-a.md")
    assert criteria is not None
    assert "caf\ufffd" in criteria[0].text.encode("utf-8").decode("utf-8")
