"""Edge cases from the independent review of port PR 3 (spec 002 AC20 to AC22, AC28, AC35).

Each test names the review finding it pins (B1 to B4, N1 to N4).
"""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import git, write_reports
from vidhi.core.ledger import Finding, Ledger, LedgerError
from vidhi.core.project import ProjectConfigError, Runner, load_project
from vidhi.services.fix_loop import check_regression, find_reverts


def _commit(repo: Path, message: str) -> str:
    """Commit every change in repo with this message and return the new commit id."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def _finding(**changes: Any) -> dict[str, Any]:
    """A valid finding as JSON data, with the given fields changed, for one edge case at a time."""
    data: dict[str, Any] = {
        "id": "R1",
        "step": "review",
        "round": 1,
        "blocking": False,
        "confidence": "high",
        "rule": "B1",
        "file": "a.py",
        "line_start": 3,
        "line_end": 4,
        "evidence": "x",
    }
    data.update(changes)
    return data


def _settings(repo: Path, extra: str) -> None:
    """Replace everything from [caps] onwards in the project settings with extra.

    The fixture's settings end with [caps] and [[runners]], so this swaps both for the case under
    test while keeping the required tables above them.
    """
    settings = repo / ".harness" / "project.toml"
    text = settings.read_text(encoding="utf-8")
    settings.write_text(text.split("[caps]")[0] + extra, encoding="utf-8")


# B1: the regression check must never write outside its temporary checkout.
@pytest.mark.AC20
def test_b1_symlink_in_the_parent_commit_cannot_redirect_the_test_write(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    write_reports(git_repo)
    outside = tmp_path_factory.mktemp("outside")
    (git_repo / "pkg").mkdir()
    (git_repo / "pkg" / "link").symlink_to(outside, target_is_directory=True)
    _commit(git_repo, "Implement AC1")
    (git_repo / "pkg" / "link").unlink()
    (git_repo / "pkg" / "link").mkdir()
    (git_repo / "pkg" / "link" / "t.py").write_text("assert True\n", encoding="utf-8")
    fix = _commit(git_repo, "Fix Q1")
    result = check_regression(
        git_repo, load_project(git_repo), fix_sha=fix, test_path="pkg/link/t.py"
    )
    assert not result.passed
    assert "outside" in result.message
    assert not (outside / "t.py").exists()


# B2: an unknown id lists the ids that are still open, not every id (AC28).
@pytest.mark.AC28
def test_b2_unknown_id_lists_only_open_findings() -> None:
    ledger = Ledger().add_dict(_finding(id="R1")).add_dict(_finding(id="R2"))
    ledger = ledger.defer("R2", by="the-owner", issue=9)
    with pytest.raises(LedgerError) as error:
        ledger.get("R9")
    assert "Open ids: R1" in str(error.value)
    assert "R2" not in str(error.value)


# B3: a ledger comment saved with Windows line endings (the GitHub web editor) still reads.
@pytest.mark.AC22
def test_b3_ledger_comment_with_crlf_line_endings_is_read() -> None:
    body = Ledger().add_dict(_finding()).to_comment("example").replace("\n", "\r\n")
    ledger = Ledger.from_comment(body, project="example")
    assert ledger is not None
    assert ledger.get("R1").evidence == "x"


# B4: settings and ledger input are checked, not trusted.
@pytest.mark.AC35
@pytest.mark.parametrize("value", ["true", "0", "-5", '"60"'])
def test_b4_caps_must_be_whole_numbers_from_1(git_repo: Path, value: str) -> None:
    _settings(git_repo, f"[caps]\nimplement = {value}\n")
    with pytest.raises(ProjectConfigError, match="implement"):
        load_project(git_repo)


@pytest.mark.AC35
def test_b4_a_runner_needs_a_command(git_repo: Path) -> None:
    _settings(git_repo, '[[runners]]\nprefix = "pkg/"\ncwd = "pkg"\n')
    with pytest.raises(ProjectConfigError, match="command"):
        load_project(git_repo)


@pytest.mark.AC22
@pytest.mark.parametrize(
    ("block", "message"),
    [
        ("[{", "broken"),
        ('{"id": "R1"}', "list"),
        ("[1]", "object"),
        ("DUPLICATE", "already exists"),
    ],
)
def test_b4_a_broken_ledger_comment_fails_clearly(block: str, message: str) -> None:
    if block == "DUPLICATE":
        block = json.dumps([_finding(), _finding()])
    body = f"<!-- harness-ledger v1 project=example -->\n```json\n{block}\n```"
    with pytest.raises(LedgerError, match=message):
        Ledger.from_comment(body, project="example")


# N1: file names with " b/" in them are read correctly from the diff.
@pytest.mark.AC21
def test_n1_reverted_line_in_a_path_with_space_b_slash_names_the_right_file(
    git_repo: Path,
) -> None:
    (git_repo / "a b").mkdir()
    target = git_repo / "a b" / "c.py"
    target.write_text("x = 1\n", encoding="utf-8")
    _commit(git_repo, "Implement AC1")
    target.write_text("x = 1\nfix = 1\n", encoding="utf-8")
    first = _commit(git_repo, "Fix R1")
    target.write_text("x = 1\n", encoding="utf-8")
    second = _commit(git_repo, "Fix R2")
    stop = find_reverts(git_repo, [first, second])
    assert stop is not None
    assert "(a b/c.py: fix = 1)" in stop


# N2: a runner that cannot run the test gives a clear result, and prefixes match whole folders.
@pytest.mark.AC20
def test_n2_runner_folder_that_does_not_hold_the_test_fails_clearly(git_repo: Path) -> None:
    _settings(
        git_repo,
        '[[runners]]\nprefix = "pkg/"\ncwd = "other"\ncommand = ["true"]\nfiles = ["*.py"]\n',
    )
    (git_repo / "pkg").mkdir()
    (git_repo / "pkg" / "a.py").write_text("x = 1\n", encoding="utf-8")
    _commit(git_repo, "Implement AC1")
    (git_repo / "pkg" / "t.py").write_text("assert True\n", encoding="utf-8")
    fix = _commit(git_repo, "Fix Q1")
    result = check_regression(git_repo, load_project(git_repo), fix_sha=fix, test_path="pkg/t.py")
    assert not result.passed
    assert "other" in result.message


@pytest.mark.AC20
def test_n2_prefix_matches_whole_folders_only(git_repo: Path) -> None:
    project = load_project(git_repo)
    assert project.runners == (Runner("pkg/", "pkg", ("python3", "{path}")),)
    result = check_regression(git_repo, project, fix_sha="HEAD", test_path="pkg_other/test_t.py")
    assert not result.passed
    assert "No test runner" in result.message


# N3: a commit given by an agent is resolved first; an option-looking value is refused.
@pytest.mark.AC20
def test_n3_fix_sha_that_looks_like_an_option_is_refused(git_repo: Path, tmp_path: Path) -> None:
    write_reports(git_repo)
    written = tmp_path / "x"
    result = check_regression(
        git_repo, load_project(git_repo), fix_sha=f"--output={written}", test_path="pkg/t.py"
    )
    assert not result.passed
    assert "commit" in result.message
    assert not list(tmp_path.glob("x*")), "git must not treat the value as an option"


# N4: line numbers make sense.
@pytest.mark.AC22
@pytest.mark.parametrize(
    "changes",
    [
        {"line_start": -3, "line_end": None},
        {"line_start": 0, "line_end": None},
        {"line_start": 5, "line_end": 4},
        {"line_start": None, "line_end": 4},
    ],
)
def test_n4_impossible_line_ranges_are_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(LedgerError, match="line"):
        Finding.from_dict(_finding(**changes))


@pytest.mark.AC21
def test_n1_reverted_line_in_a_quoted_path_names_that_file(git_repo: Path) -> None:
    (git_repo / "other.py").write_text("y = 1\n", encoding="utf-8")
    target = git_repo / 'q"x.py'
    target.write_text("x = 1\n", encoding="utf-8")
    _commit(git_repo, "Implement AC1")
    target.write_text("x = 1\nfix = 1\n", encoding="utf-8")
    first = _commit(git_repo, "Fix R1")
    target.write_text("x = 1\n", encoding="utf-8")
    second = _commit(git_repo, "Fix R2")
    stop = find_reverts(git_repo, [first, second])
    assert stop is not None
    assert '(q"x.py: fix = 1)' in stop


# Re-review R1: folders on the way must not be created through a symlink either.
@pytest.mark.AC20
def test_b1_no_folder_is_created_through_a_symlink_in_the_parent_commit(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    write_reports(git_repo)
    outside = tmp_path_factory.mktemp("outside")
    (git_repo / "pkg").mkdir()
    (git_repo / "pkg" / "link").symlink_to(outside, target_is_directory=True)
    _commit(git_repo, "Implement AC1")
    (git_repo / "pkg" / "link").unlink()
    (git_repo / "pkg" / "link" / "new" / "deep").mkdir(parents=True)
    (git_repo / "pkg" / "link" / "new" / "deep" / "t.py").write_text("assert True\n", "utf-8")
    fix = _commit(git_repo, "Fix Q1")
    result = check_regression(
        git_repo, load_project(git_repo), fix_sha=fix, test_path="pkg/link/new/deep/t.py"
    )
    assert not result.passed
    assert "outside" in result.message
    assert not (outside / "new").exists()


# Re-review R2: a test that is a symlink in the fix commit proves nothing.
@pytest.mark.AC20
def test_symlinked_test_file_in_the_fix_commit_is_refused(git_repo: Path) -> None:
    write_reports(git_repo)
    (git_repo / "pkg").mkdir()
    (git_repo / "pkg" / "ok.py").write_text("assert True\n", encoding="utf-8")
    _commit(git_repo, "Implement AC1")
    (git_repo / "pkg" / "t.py").symlink_to("ok.py")
    fix = _commit(git_repo, "Fix Q1")
    result = check_regression(git_repo, load_project(git_repo), fix_sha=fix, test_path="pkg/t.py")
    assert not result.passed
    assert "regular file" in result.message


# Re-review R4: find_reverts resolves the commits it is given before handing them to git.
@pytest.mark.AC21
def test_find_reverts_refuses_an_option_looking_commit(git_repo: Path, tmp_path: Path) -> None:
    written = tmp_path / "pwn"
    with pytest.raises(ValueError, match="not a commit"):
        find_reverts(git_repo, ["HEAD", f"--output={written}"])
    assert not list(tmp_path.glob("pwn*"))


# Re-review R5: the result must not depend on the person's git settings.
@pytest.mark.AC21
def test_find_reverts_ignores_a_diff_noprefix_setting(git_repo: Path) -> None:
    git(git_repo, "config", "diff.noprefix", "true")
    (git_repo / "a.py").write_text("x = 1\n", encoding="utf-8")
    (git_repo / "b.py").write_text("fix = 1\n", encoding="utf-8")
    _commit(git_repo, "Implement AC1")
    (git_repo / "a.py").write_text("x = 1\nfix = 1\n", encoding="utf-8")
    first = _commit(git_repo, "Fix R1")
    (git_repo / "b.py").write_text("y = 1\n", encoding="utf-8")
    second = _commit(git_repo, "Fix R2")
    assert find_reverts(git_repo, [first, second]) is None
