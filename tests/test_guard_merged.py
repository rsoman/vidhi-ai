"""The test guard accepts what merging the default branch makes of a frozen test, and only the
files a test dispute named."""

from pathlib import Path

import pytest

from tests.conftest import git
from vidhi.core.project import Project, load_project
from vidhi.services.test_guard import check_tests

FROZEN = "def test_a():\n    assert 1\n\n\ndef test_b():\n    assert 1\n\n\n" + "# end\n" * 5


@pytest.fixture
def repo(git_repo: Path) -> Path:
    """A repository on main with two tests, and a branch where the tests are frozen."""
    (git_repo / "backend/tests").mkdir(parents=True, exist_ok=True)
    (git_repo / "backend/tests/test_x.py").write_text(FROZEN, encoding="utf-8")
    (git_repo / "backend/tests/test_y.py").write_text(FROZEN, encoding="utf-8")
    _commit(git_repo, "Start")
    git(git_repo, "branch", "-M", "main")
    git(git_repo, "checkout", "-qb", "work")
    (git_repo / "src.py").write_text("a = 1\n", encoding="utf-8")
    _commit(git_repo, "Red: tests")
    git(git_repo, "tag", "freeze")
    return git_repo


@pytest.fixture
def project(repo: Path) -> Project:
    """The example project."""
    return load_project(repo)


def _commit(repo: Path, message: str) -> None:
    """Commit everything."""
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)


def _on_main(repo: Path, path: str, text: str) -> None:
    """Change a file on main, then merge main into the branch."""
    git(repo, "checkout", "-q", "main")
    (repo / path).write_text(text, encoding="utf-8")
    _commit(repo, "Main moves on")
    git(repo, "checkout", "-q", "work")
    git(repo, "merge", "-q", "--no-edit", "main")


def _guard(repo: Path, project: Project, **more: object) -> tuple[bool, str]:
    """Run the guard on the branch as it is."""
    result = check_tests(
        repo, project, freeze="freeze", head="HEAD", base="main", **{"allowed": False, **more}
    )
    return result.passed, result.message


@pytest.mark.spec056_AC7
def test_a_test_file_taken_over_from_main_is_not_a_change(repo: Path, project: Project) -> None:
    _on_main(repo, "backend/tests/test_x.py", FROZEN.replace("assert 1", "assert 2", 1))
    assert _guard(repo, project)[0]


@pytest.mark.spec056_AC7
def test_what_git_makes_of_both_sides_is_not_a_change(repo: Path, project: Project) -> None:
    (repo / "backend/tests/test_x.py").write_text(
        FROZEN + "def test_c():\n    pass\n", encoding="utf-8"
    )
    _commit(repo, "Red: one more")
    git(repo, "tag", "-f", "freeze")
    _on_main(repo, "backend/tests/test_x.py", FROZEN.replace("assert 1", "assert 2", 1))
    assert _guard(repo, project)[0]


@pytest.mark.spec056_AC7
def test_a_change_on_top_of_the_merge_still_fails(repo: Path, project: Project) -> None:
    _on_main(repo, "backend/tests/test_x.py", FROZEN.replace("assert 1", "assert 2", 1))
    path = repo / "backend/tests/test_x.py"
    path.write_text(path.read_text(encoding="utf-8").replace("assert 2", "assert 3"), "utf-8")
    _commit(repo, "Weaken")
    passed, message = _guard(repo, project)
    assert not passed
    assert "backend/tests/test_x.py" in message


@pytest.mark.spec056_AC10
def test_only_the_excused_files_may_change(repo: Path, project: Project) -> None:
    for name in ("x", "y"):
        (repo / f"backend/tests/test_{name}.py").write_text("def test_a():\n    pass\n", "utf-8")
    _commit(repo, "Change both")
    passed, message = _guard(repo, project, excused=frozenset({"backend/tests/test_x.py"}))
    assert not passed
    assert "backend/tests/test_y.py" in message
    assert "backend/tests/test_x.py" not in message
