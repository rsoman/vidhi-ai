"""Edge cases from the second independent review of port PR 4 (findings C1 to C4, and N).

Sample secrets are built at run time from pieces, so this file holds no real-looking secret.
"""

from pathlib import Path

import pytest

from tests.conftest import git
from tests.fakes import FakeGitHub
from vidhi.adapters.claude_cli import minimal_env
from vidhi.config.wiring import client_for
from vidhi.core.context import PrContext
from vidhi.core.guard import decide
from vidhi.core.project import Project, load_project
from vidhi.services.owner_commands import changed_since
from vidhi.services.secret_scan import scan_added_lines
from vidhi.services.test_guard import check_pr, check_tests

TOKEN = "ghp" + "_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
# File names git quotes even with core.quotePath=false: a double quote, a tab, a newline.
ODD_NAMES = ['q"x.py', "tab\tx.py", "new\nline.py", "é.py"]


def _commit(repo: Path, message: str) -> str:
    """Commit every change in repo and return the new commit id."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


# C1: the test guard reads every file name, however git would quote it.
@pytest.mark.AC12
@pytest.mark.parametrize("name", ODD_NAMES)
def test_c1_a_protected_file_with_an_odd_name_is_caught(git_repo: Path, name: str) -> None:
    base = _commit(git_repo, "base")
    (git_repo / ".github").mkdir(exist_ok=True)
    (git_repo / ".github" / name).write_text("x\n", encoding="utf-8")
    _commit(git_repo, "Scenarios: AC1")
    github = FakeGitHub(head_sha=git(git_repo, "rev-parse", "HEAD"))
    result = check_pr(
        git_repo,
        PrContext(
            load_project(git_repo), github, frozenset({"the-owner"}), frozenset({"the-owner"})
        ),
        pr=7,
        base=base,
    )
    assert not result.passed
    assert "protected" in result.message


@pytest.mark.AC12
@pytest.mark.parametrize("name", ODD_NAMES)
def test_c1_a_frozen_test_with_an_odd_name_is_caught(git_repo: Path, name: str) -> None:
    folder = git_repo / "backend" / "tests"
    folder.mkdir(parents=True)
    (folder / name).write_text("assert True\n", encoding="utf-8")
    freeze = _commit(git_repo, "Red: AC1")
    (folder / name).write_text("assert 1\n", encoding="utf-8")
    head = _commit(git_repo, "Implement AC1")
    result = check_tests(git_repo, load_project(git_repo), freeze=freeze, head=head, allowed=False)
    assert not result.passed
    assert name in result.message


# C2: the secret scan reads files git would show as binary.
@pytest.mark.spec001_AC27
def test_c2_scan_reads_a_file_marked_not_to_diff(git_repo: Path) -> None:
    (git_repo / ".gitattributes").write_text("*.dat -diff\n", encoding="utf-8")
    base = _commit(git_repo, "base")
    (git_repo / "secret.dat").write_text(f"x\n{TOKEN}\n", encoding="utf-8")
    head = _commit(git_repo, "Implement AC1")
    assert [(f.file, f.line) for f in scan_added_lines(git_repo, base=base, head=head)] == [
        ("secret.dat", 2)
    ]


@pytest.mark.spec001_AC27
def test_c2_scan_reads_a_file_with_a_nul_byte(git_repo: Path) -> None:
    base = _commit(git_repo, "base")
    (git_repo / "blob.bin").write_bytes(b"\x00\n" + TOKEN.encode() + b"\n")
    head = _commit(git_repo, "Implement AC1")
    assert [(f.file, f.line) for f in scan_added_lines(git_repo, base=base, head=head)] == [
        ("blob.bin", 2)
    ]


# C3: git's inter-hunk context setting does not merge hunks or shift line numbers.
@pytest.mark.AC16
def test_c3_hunks_stay_apart_whatever_the_inter_hunk_setting(git_repo: Path) -> None:
    git(git_repo, "config", "diff.interHunkContext", "5")
    (git_repo / "f.py").write_text("".join(f"{n}\n" for n in range(1, 11)), encoding="utf-8")
    base = _commit(git_repo, "Implement AC1")
    text = (git_repo / "f.py").read_text(encoding="utf-8")
    (git_repo / "f.py").write_text(text.replace("2\n", "two\n").replace("6\n", "six\n"))
    _commit(git_repo, "Fix R1")
    assert changed_since(git_repo, base) == {"f.py": [(2, 2), (6, 6)]}


@pytest.mark.spec001_AC27
def test_c3_scan_line_numbers_hold_whatever_the_inter_hunk_setting(git_repo: Path) -> None:
    git(git_repo, "config", "diff.interHunkContext", "5")
    (git_repo / "f.py").write_text("".join(f"{n}\n" for n in range(1, 11)), encoding="utf-8")
    base = _commit(git_repo, "base")
    text = (git_repo / "f.py").read_text(encoding="utf-8")
    (git_repo / "f.py").write_text(text.replace("2\n", "two\n").replace("6\n", f"{TOKEN}\n"))
    head = _commit(git_repo, "Implement AC1")
    assert [(f.file, f.line) for f in scan_added_lines(git_repo, base=base, head=head)] == [
        ("f.py", 6)
    ]


# C4: a team run cannot point the GitHub CLI or git back at the person's stored sign-in.
@pytest.mark.spec001_AC26
@pytest.mark.parametrize(
    "command",
    [
        "GH_CONFIG_DIR=$HOME/.config/gh gh pr list",
        "env -u GH_TOKEN gh pr list",
        "unset GH_TOKEN; gh pr list",
        "GIT_CONFIG_COUNT=0 git push origin feature",
        "export GIT_CONFIG_VALUE_0=store; git push",
        "git -c credential.helper=store push origin feature",
        "git -c 'credential.helper=' push origin feature",
        "GH_TOKEN=other gh pr list",
        "GITHUB_TOKEN=other gh pr list",
    ],
)
def test_c4_changing_the_sign_in_isolation_is_blocked(example_repo: Path, command: str) -> None:
    decision = decide("engineer", "Bash", {"command": command}, load_project(example_repo))
    assert not decision.allowed


@pytest.mark.spec001_AC26
@pytest.mark.parametrize("command", ["gh pr view 7", "git push origin feature", "echo $GH_TOKEN"])
def test_c4_ordinary_commands_still_run(example_repo: Path, command: str) -> None:
    decision = decide("engineer", "Bash", {"command": command}, load_project(example_repo))
    assert decision.allowed, decision.reason


# N: a freeze point that is not a commit fails clearly, and never reaches git as an option.
@pytest.mark.AC12
@pytest.mark.parametrize("freeze", ["0" * 40, "--output=x"])
def test_n_a_freeze_point_that_is_not_a_commit_fails_clearly(git_repo: Path, freeze: str) -> None:
    head = _commit(git_repo, "Implement AC1")
    result = check_tests(git_repo, load_project(git_repo), freeze=freeze, head=head, allowed=False)
    assert not result.passed
    assert "not a commit" in result.message
    assert not (git_repo / "x").exists()


# N: agents run harness-ledger with GH_TOKEN only; the client accepts it.
@pytest.mark.AC29
def test_n_the_client_accepts_the_agent_token(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setenv("GH_TOKEN", "app-token")
    project: Project = load_project(example_repo)
    assert client_for(project)._token == "app-token"  # noqa: S105 (a sample value)


# N: the run keeps the names the harness needs to know who is trusted, and nothing else.
@pytest.mark.spec001_AC26
def test_n_the_owner_variable_and_agent_slug_reach_the_run(tmp_path: Path) -> None:
    source = {"PATH": "/usr/bin", "HARNESS_OWNER": "the-owner", "VIDHI_AGENT_SLUG": "acme-team"}
    env = minimal_env(source, role="engineer", gh_config=tmp_path, keep=("HARNESS_OWNER",))
    assert env["HARNESS_OWNER"] == "the-owner"
    assert env["VIDHI_AGENT_SLUG"] == "acme-team"


@pytest.mark.spec001_AC26
@pytest.mark.parametrize("name", ["GITHUB_TOKEN", "VIDHI_AGENT_KEY", "GH_CONFIG_DIR"])
def test_n_a_settings_file_cannot_pass_a_sign_in_through(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValueError, match="sign-in"):
        minimal_env({name: "owner-secret"}, role="engineer", gh_config=tmp_path, keep=(name,))


# Round 3: appending to a sign-in variable and pointing git at another SSH command are blocked.
@pytest.mark.spec001_AC26
@pytest.mark.parametrize(
    "command",
    [
        "GH_CONFIG_DIR+=x gh pr list",
        "GIT_SSH_COMMAND='ssh -i k' git push",
        "git -c core.sshCommand=x push",
    ],
)
def test_r3_more_ways_to_change_the_sign_in_are_blocked(example_repo: Path, command: str) -> None:
    decision = decide("engineer", "Bash", {"command": command}, load_project(example_repo))
    assert not decision.allowed


# Round 3: only a variable named as an owner login may be kept, never one that holds a sign-in.
@pytest.mark.spec001_AC26
@pytest.mark.parametrize("name", ["APPDATA", "SSH_AUTH_SOCK", "GITHUB_PAT"])
def test_r3_only_an_owner_name_may_be_kept(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValueError, match="sign-in"):
        minimal_env({name: "x"}, role="engineer", gh_config=tmp_path, keep=(name,))
