"""Unit test: lines that look like diff headers are still counted (spec 002 AC21, C70)."""

from pathlib import Path

from tests.conftest import git
from vidhi.services.fix_loop import find_reverts


def _commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def test_a_reverted_sql_comment_line_is_found(git_repo: Path) -> None:
    (git_repo / "schema.sql").write_text("select 1;\n", encoding="utf-8")
    _commit(git_repo, "Implement AC1")
    (git_repo / "schema.sql").write_text("-- keep rows small\nselect 1;\n", encoding="utf-8")
    first = _commit(git_repo, "Fix R1")
    (git_repo / "schema.sql").write_text("select 1;\n", encoding="utf-8")
    second = _commit(git_repo, "Fix R2")
    stop = find_reverts(git_repo, [first, second])
    assert stop is not None
    assert "-- keep rows small" in stop
