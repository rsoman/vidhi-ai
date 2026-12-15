"""Unit test for the frozen-test append rule (spec 002 AC12, review of #60)."""

from pathlib import Path

from tests.conftest import git
from vidhi.core.project import load_project
from vidhi.services.test_guard import check_tests


def test_text_added_to_a_last_line_without_newline_fails_the_guard(git_repo: Path) -> None:
    test_file = git_repo / "backend" / "tests" / "test_words.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text("def test_it():\n    assert False", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "Red: words")
    freeze = git(git_repo, "rev-parse", "HEAD")
    test_file.write_text("def test_it():\n    assert False or True\n", encoding="utf-8")
    git(git_repo, "commit", "-q", "-am", "Implement AC1")
    result = check_tests(
        git_repo, load_project(git_repo), freeze=freeze, head="HEAD", allowed=False
    )
    assert not result.passed
