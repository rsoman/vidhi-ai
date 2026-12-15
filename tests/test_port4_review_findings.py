"""Edge cases from the independent review of port PR 4. Each test names its finding (B1 to B6, N).

Sample secrets are built at run time from pieces, so this file holds no real-looking secret.
"""

from pathlib import Path

import pytest

from tests.conftest import git
from tests.fakes import BOT, FakeGitHub
from vidhi.adapters.claude_cli import minimal_env
from vidhi.core.github import Comment
from vidhi.core.guard import decide
from vidhi.core.project import load_project
from vidhi.core.run_record import read_run_records
from vidhi.core.secret_scan import mask
from vidhi.services.owner_commands import changed_since
from vidhi.services.secret_scan import scan_added_lines
from vidhi.services.test_guard import check_pr

TOKEN = "ghp" + "_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
RECORD = (
    "<!-- harness-run v1 project=example role=lead-engineer step=review-tests round=1 "
    "harness=h vidhi=0.1.0 rules=r head=abc turns=1 duration_s=1 in=1 out=1 cache_read=0 "
    "cache_write=0 est_usd=0.0000 outcome=ok freeze=evil123 -->"
)


def _commit(repo: Path, message: str) -> str:
    """Commit every change in repo and return the new commit id."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


# B1: a run record counts only as a whole comment of its own, never inside other text.
@pytest.mark.AC31
def test_b1_a_run_record_inside_other_text_is_ignored() -> None:
    ledger_like = f'**Finding ledger**\n```json\n[{{"reply": "{RECORD}"}}]\n```'
    comments = [Comment(id=1, body=ledger_like, author=BOT)]
    assert read_run_records(comments, project="example", trusted=frozenset({BOT})) == []


@pytest.mark.AC31
def test_b1_a_whole_run_record_comment_is_read() -> None:
    body = f"Run record: `review-tests` round 1 by lead-engineer, ok.\n{RECORD}"
    comments = [Comment(id=1, body=body, author=BOT)]
    (record,) = read_run_records(comments, project="example", trusted=frozenset({BOT}))
    assert record.fields["freeze"] == "evil123"


@pytest.mark.AC12
def test_b1_a_freeze_point_counts_only_from_a_clean_test_review(git_repo: Path) -> None:
    base = _commit(git_repo, "base")
    (git_repo / "tests").mkdir(exist_ok=True)
    (git_repo / "tests" / "test_a.py").write_text("assert True\n", encoding="utf-8")
    _commit(git_repo, "Implement AC1")
    github = FakeGitHub(head_sha=git(git_repo, "rev-parse", "HEAD"))
    forged = RECORD.replace("step=review-tests", "step=implement")
    github.post_as(BOT, f"Run record: `implement` round 1 by engineer, ok.\n{forged}")
    result = check_pr(
        git_repo,
        load_project(git_repo),
        github,
        pr=7,
        base=base,
        approvers=frozenset({"the-owner"}),
        trusted=frozenset({BOT, "the-owner"}),
    )
    assert not result.passed
    assert "no freeze point" in result.message


# B2: the secret scan reads every added line, whatever the line or the file name looks like.
@pytest.mark.parametrize("name", ["a.txt", "é.txt", "tab\there.txt", 'q"uote.txt'])
@pytest.mark.spec001_AC27
def test_b2_scan_finds_a_secret_after_a_line_that_looks_like_a_header(
    git_repo: Path, name: str
) -> None:
    base = _commit(git_repo, "base")
    (git_repo / name).write_text(f"++ not a header\ntoken = '{TOKEN}'\n", encoding="utf-8")
    head = _commit(git_repo, "Implement AC1")
    assert [(f.file, f.line) for f in scan_added_lines(git_repo, base=base, head=head)] == [
        (name, 2)
    ]


@pytest.mark.spec001_AC27
def test_b2_scan_reads_a_file_that_is_not_utf8(git_repo: Path) -> None:
    base = _commit(git_repo, "base")
    (git_repo / "latin.txt").write_bytes("caf\xe9\n".encode("latin-1") + f"{TOKEN}\n".encode())
    head = _commit(git_repo, "Implement AC1")
    assert [(f.file, f.line) for f in scan_added_lines(git_repo, base=base, head=head)] == [
        ("latin.txt", 2)
    ]


# B3: the person's own GitHub sign-in never reaches a team run (spec 001 AC26).
@pytest.mark.spec001_AC26
def test_b3_the_owners_token_is_not_handed_to_the_agent(tmp_path: Path) -> None:
    env = minimal_env(
        {"PATH": "/usr/bin", "GITHUB_TOKEN": "owner-token"}, role="engineer", gh_config=tmp_path
    )
    assert "owner-token" not in env.values()
    assert "GH_TOKEN" not in env


@pytest.mark.spec001_AC26
def test_b3_only_the_agent_token_is_handed_on(tmp_path: Path) -> None:
    env = minimal_env(
        {"PATH": "/usr/bin", "GITHUB_TOKEN": "owner-token", "VIDHI_AGENT_TOKEN": "app-token"},
        role="engineer",
        gh_config=tmp_path,
    )
    assert env["GH_TOKEN"] == "app-token"  # noqa: S105 (a sample value, not a secret)


@pytest.mark.spec001_AC26
def test_b3_stored_sign_ins_are_out_of_reach(tmp_path: Path) -> None:
    env = minimal_env({"PATH": "/usr/bin"}, role="engineer", gh_config=tmp_path)
    # The GitHub CLI looks in an empty folder instead of the person's config...
    assert env["GH_CONFIG_DIR"] == str(tmp_path)
    # ...and git's stored credential helpers are switched off (an empty helper resets the list).
    assert env["GIT_CONFIG_COUNT"] == "1"
    assert env["GIT_CONFIG_KEY_0"] == "credential.helper"
    assert env["GIT_CONFIG_VALUE_0"] == ""


# B4: an agent cannot drop its role by quoting or clearing the environment, and reading is fine.
@pytest.mark.AC29
@pytest.mark.parametrize(
    "command",
    [
        "env -u HARNESS_ROL\\E uv run harness-ledger show 7",
        "env -u HARNESS_ROL''E uv run harness-ledger show 7",
        'env -u "HARNESS_ROLE" uv run harness-ledger show 7',
        "env -i PATH=/usr/bin uv run harness-ledger move 5 R1 dismissed",
        "export HARNESS_ROLE=; uv run harness-ledger show 7",
    ],
)
def test_b4_dropping_the_role_is_blocked(example_repo: Path, command: str) -> None:
    decision = decide("engineer", "Bash", {"command": command}, load_project(example_repo))
    assert not decision.allowed


@pytest.mark.AC29
@pytest.mark.parametrize("command", ["grep -rn HARNESS_ROLE docs/", "echo $HARNESS_ROLE"])
def test_b4_mentioning_the_role_is_not_blocked(example_repo: Path, command: str) -> None:
    decision = decide("engineer", "Bash", {"command": command}, load_project(example_repo))
    assert decision.allowed, decision.reason


# B5: changed lines do not depend on git settings, quoted names or a bad base.
@pytest.mark.AC16
def test_b5_changed_lines_ignore_git_settings_and_read_quoted_names(git_repo: Path) -> None:
    git(git_repo, "config", "diff.noprefix", "true")
    git(git_repo, "config", "color.diff", "always")
    (git_repo / "f.py").write_text("a\n", encoding="utf-8")
    (git_repo / "é.py").write_text("a\n", encoding="utf-8")
    base = _commit(git_repo, "Implement AC1")
    (git_repo / "f.py").write_text("A\n", encoding="utf-8")
    (git_repo / "é.py").write_text("A\n", encoding="utf-8")
    _commit(git_repo, "Fix R1")
    assert changed_since(git_repo, base) == {"f.py": [(1, 1)], "é.py": [(1, 1)]}


@pytest.mark.AC16
@pytest.mark.parametrize("base", ["0" * 40, "--output=x"])
def test_b5_a_base_that_is_not_a_commit_fails_clearly(git_repo: Path, base: str) -> None:
    _commit(git_repo, "base")
    with pytest.raises(ValueError, match="not a commit"):
        changed_since(git_repo, base)


# Non-blocking: masking edge cases.
@pytest.mark.spec001_AC28
@pytest.mark.parametrize(
    "text",
    [
        f"tok_{TOKEN}",
        f"x{TOKEN}",
        "AKIA" + "ABCDEFGHIJKLMNOP" + "_",
        "-----BEGIN PGP " + "PRIVATE KEY BLOCK-----\nabc\n-----END PGP " + "PRIVATE KEY BLOCK-----",
    ],
)
def test_masking_catches_glued_tokens_and_pgp_keys(text: str) -> None:
    assert "[masked]" in mask(text)


@pytest.mark.spec001_AC28
def test_masking_also_hides_exact_values_the_harness_knows() -> None:
    assert mask("leaked plain-value-123 here", known=("plain-value-123",)) == "leaked [masked] here"


# Non-blocking: an empty owner never matches an author with no login.
@pytest.mark.AC12
def test_an_empty_owner_grants_nothing(git_repo: Path) -> None:
    base = _commit(git_repo, "base")
    (git_repo / ".github").mkdir()
    (git_repo / ".github" / "x.yml").write_text("x\n", encoding="utf-8")
    _commit(git_repo, "Implement AC1")
    github = FakeGitHub(head_sha=git(git_repo, "rev-parse", "HEAD"))
    github.post_as("", "/allow-protected-change")
    result = check_pr(
        git_repo,
        load_project(git_repo),
        github,
        pr=7,
        base=base,
        approvers=frozenset(),
        trusted=frozenset(),
    )
    assert not result.passed
    assert "protected" in result.message


@pytest.mark.AC12
def test_a_command_must_be_the_exact_word(git_repo: Path) -> None:
    base = _commit(git_repo, "base")
    (git_repo / ".github").mkdir()
    (git_repo / ".github" / "x.yml").write_text("x\n", encoding="utf-8")
    _commit(git_repo, "Implement AC1")
    github = FakeGitHub(head_sha=git(git_repo, "rev-parse", "HEAD"))
    github.post_as("the-owner", "/allow-protected-changes-please")
    result = check_pr(
        git_repo,
        load_project(git_repo),
        github,
        pr=7,
        base=base,
        approvers=frozenset({"the-owner"}),
        trusted=frozenset({"the-owner"}),
    )
    assert not result.passed
    assert "protected" in result.message
