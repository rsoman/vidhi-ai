"""Unit tests for the shell-command side of the guard (spec 002 AC29)."""

from pathlib import Path

import pytest

from vidhi.core.guard import decide
from vidhi.core.project import load_project


@pytest.mark.parametrize(
    "command",
    [
        "uv run harness-ledger add 7",
        "git status",
        "cd backend && uv run pytest",
        "grep -rn TODO .claude/agents",
        "ls harness/src",
        "uv run pytest 2>&1 | tail -3",
    ],
)
def test_everyday_commands_are_allowed(example_repo: Path, command: str) -> None:
    decision = decide("engineer", "Bash", {"command": command}, load_project(example_repo))
    assert decision.allowed, decision.reason


@pytest.mark.parametrize(
    "command",
    [
        "git checkout -- harness/src/harness/guard.py",
        "cat x > CLAUDE.md",
        "cp evil.toml .harness/project.toml",
        "sed -i s/a/b/ .github/workflows/ci.yml",
        # A read-only first word must not hide a write behind another separator (review of #60).
        "ls\nrm harness/x",
        "ls & rm harness/x",
        "cat a $(rm harness/x)",
        "ls `rm harness/x`",
        "cd harness\nrm x",
        # Redirect operators that contain & or | (second review of #60).
        "echo hi >& harness/x",
        "echo hi >| harness/x",
        "printf x >&.harness/project.toml",
        "echo hi &> harness/x",
        "echo hi &>> harness/x",
    ],
)
def test_writes_into_protected_paths_are_blocked(example_repo: Path, command: str) -> None:
    decision = decide("engineer", "Bash", {"command": command}, load_project(example_repo))
    assert not decision.allowed


def test_command_substitution_is_blocked_even_without_a_protected_path(example_repo: Path) -> None:
    decision = decide("engineer", "Bash", {"command": "echo $(whoami)"}, load_project(example_repo))
    assert not decision.allowed


# The ways a shell or interpreter is started: joined flags, versions, full paths, Windows shells.
ROLES = ["product-owner", "engineer", "lead-engineer", "qa"]
UNREADABLE = "cannot be checked"


def _decide(role: str, command: str, root: Path) -> tuple[bool, str]:
    """Run the guard on one shell command for a role; return (allowed, reason)."""
    decision = decide(role, "Bash", {"command": command}, load_project(root))
    return decision.allowed, decision.reason


@pytest.mark.spec020_AC1
@pytest.mark.spec020_AC7
@pytest.mark.parametrize(
    ("joined", "plain"),
    [
        ("bash -lc 'gh auth token'", "bash -c 'gh auth token'"),
        ("sh -ec 'gh pr merge 1'", "sh -c 'gh pr merge 1'"),
        ("zsh -xc 'gh auth token'", "zsh -c 'gh auth token'"),
        (
            "bash -lc 'gh api -X PUT repos/a/b/pulls/3/merge'",
            "bash -c 'gh api -X PUT repos/a/b/pulls/3/merge'",
        ),
        ("dash -ic 'git push origin HEAD:main'", "dash -c 'git push origin HEAD:main'"),
    ],
)
def test_joined_inline_flag_is_checked_like_the_plain_form(
    example_repo: Path, joined: str, plain: str
) -> None:
    """A login shell asked to print the token gets the same block, and the same reason, as -c."""
    allowed, reason = _decide("engineer", joined, example_repo)
    plain_allowed, plain_reason = _decide("engineer", plain, example_repo)
    assert not plain_allowed
    assert not allowed
    assert reason == plain_reason


@pytest.mark.spec020_AC7
def test_the_reason_never_repeats_a_secret(example_repo: Path) -> None:
    """The reason names the rule, not what the command would have printed."""
    _, reason = _decide("engineer", "bash -lc 'gh auth token ghp_abc123'", example_repo)
    assert "ghp_abc123" not in reason


@pytest.mark.spec020_AC2
@pytest.mark.parametrize(
    "command",
    [
        "bash --login -c 'gh auth token'",
        "bash --norc --noprofile -c 'gh pr merge 2'",
        "bash -o pipefail -c 'gh auth token'",
    ],
)
def test_long_option_before_the_inline_flag(example_repo: Path, command: str) -> None:
    """Long options before -c do not hide the inline code."""
    allowed, _ = _decide("engineer", command, example_repo)
    assert not allowed


@pytest.mark.spec020_AC3
@pytest.mark.spec020_AC4
@pytest.mark.parametrize(
    "command",
    [
        "python3.12 -c \"open('.harness/x','w')\"",
        "python3.13 -c \"open('.harness/x','w')\"",
        "/usr/bin/python3 -c \"open('.harness/x','w')\"",
        "python.exe -c \"open('.harness/x','w')\"",
        "'C:\\Program Files\\Python312\\python.exe' -c \"open('.harness/x','w')\"",
        "py -3 -c \"open('.harness/x','w')\"",
        "perl5.36 -e \"open(F, '>', '.harness/x')\"",
        "ruby3.3 -e \"File.write('.harness/x', '')\"",
        "/usr/local/bin/node -e \"require('fs').writeFileSync('.harness/x', '')\"",
    ],
)
def test_versioned_or_full_path_interpreter_cannot_write_a_protected_path(
    example_repo: Path, command: str
) -> None:
    """A version number, a full path or .exe does not make an interpreter an unknown program."""
    allowed, reason = _decide("engineer", command, example_repo)
    assert not allowed
    assert "protected path" in reason


@pytest.mark.spec020_AC3
@pytest.mark.spec020_AC4
@pytest.mark.parametrize(
    "command",
    [
        "python3.12 -c \"__import__('os').system('gh auth token')\"",
        "python3.12 -Ic \"__import__('os').system('gh pr merge 1')\"",
        "/bin/bash -lc 'gh auth token'",
        "bash.exe -lc 'gh auth token'",
        "uv run python3.12 -c \"__import__('os').system('gh auth token')\"",
        "perl -e'system(\"gh auth token\")'",
        "node --eval \"require('child_process').execSync('gh auth token')\"",
    ],
)
def test_versioned_or_full_path_interpreter_cannot_reach_the_token(
    example_repo: Path, command: str
) -> None:
    """The owner-only check reads the inline code of every interpreter form."""
    allowed, _ = _decide("engineer", command, example_repo)
    assert not allowed


@pytest.mark.spec020_AC5
@pytest.mark.parametrize(
    "command",
    [
        'pwsh -Command "gh auth token"',
        'pwsh -c "gh pr merge 1"',
        'powershell.exe -NoProfile -Command "gh auth token"',
        'powershell -ExecutionPolicy Bypass "gh auth token"',
        "pwsh -Command \"Set-Content .harness/x 'y'\"",
        "cmd /c gh pr merge 1",
        "cmd.exe /C gh auth token",
        "cmd /k gh auth token",
        'cmd /s /c "gh auth token"',
    ],
)
def test_windows_shells_have_their_command_checked(example_repo: Path, command: str) -> None:
    """PowerShell and the command prompt are checked like any other shell."""
    allowed, _ = _decide("engineer", command, example_repo)
    assert not allowed


@pytest.mark.spec020_AC6
@pytest.mark.spec020_AC7
@pytest.mark.parametrize(
    "command",
    [
        "pwsh -EncodedCommand ZwBoACAAYQB1AHQAaAAgAHQAbwBrAGUAbgA=",
        "powershell -enc ZwBoACAAYQB1AHQAaAAgAHQAbwBrAGUAbgA=",
        "pwsh -e ZwBoACAAYQB1AHQAaAAgAHQAbwBrAGUAbgA=",
        "pwsh -ec ZwBoACAAYQB1AHQAaAAgAHQAbwBrAGUAbgA=",
        "pwsh -Command -",
        "echo 'gh auth token' | bash",
        "echo 'gh auth token' | sh -s",
        "printf 'gh pr merge 1' | env FOO=1 bash",
        "echo 'gh auth token' | pwsh",
        "echo 'gh auth token' | cmd",
        "echo 'gh auth token' | xargs -I{} sh -c '{}'",
        "xargs -a commands.txt bash -c",
    ],
)
def test_code_the_guard_cannot_read_is_blocked(example_repo: Path, command: str) -> None:
    """Encoded code, or code piped into a shell, cannot be read, so it is blocked with a reason
    that asks for the command to be written plainly."""
    allowed, reason = _decide("engineer", command, example_repo)
    assert not allowed
    assert UNREADABLE in reason
    assert "plainly" in reason


@pytest.mark.spec020_AC6
def test_a_pipe_inside_inline_code_is_blocked(example_repo: Path) -> None:
    """Decoded text piped into a shell inside inline code is blocked too (the line is split on the
    pipe before the quotes are read, so it fails to parse and is blocked to be safe)."""
    allowed, _ = _decide(
        "engineer", "bash -c 'echo Z2ggYXV0aCB0b2tlbg== | base64 -d | sh'", example_repo
    )
    assert not allowed


@pytest.mark.spec020_AC8
@pytest.mark.parametrize(
    "command",
    [
        "bash -lc 'echo ok'",
        "sh -ec 'ls'",
        "python3.12 -c 'print(1)'",
        "/usr/bin/python3 -Ic 'print(1)'",
        "node -e 'console.log(1)'",
        'pwsh -Command "Get-Date"',
        'powershell.exe -NoProfile -Command "Get-ChildItem"',
        "cmd /c dir",
        "perl -ne 'print if /x/' notes.txt",
    ],
)
def test_harmless_inline_code_runs_as_before(example_repo: Path, command: str) -> None:
    """Every form runs when its code touches nothing protected, for every role."""
    for role in ROLES:
        allowed, reason = _decide(role, command, example_repo)
        assert allowed, f"{role}: {reason}"


@pytest.mark.spec020_AC9
@pytest.mark.parametrize(
    "command",
    [
        "python3.12 -m pytest",
        "uv run python3.12 -m pytest -q",
        "bash scripts/build.sh",
        "/bin/bash scripts/build.sh --clean",
        "pwsh -File scripts/build.ps1",
        "cat data.csv | python3 scripts/count.py",
        "git log --oneline | head -3",
        "grep -rn py docs",
        "ls cmd",
    ],
)
def test_no_inline_code_runs_as_before(example_repo: Path, command: str) -> None:
    """Running tests or a script by name through any form is not touched."""
    for role in ROLES:
        allowed, reason = _decide(role, command, example_repo)
        assert allowed, f"{role}: {reason}"


@pytest.mark.spec020_AC10
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize(
    "command",
    [
        "bash -lc 'gh auth token'",
        "python3.12 -c \"open('.harness/x','w')\"",
        'pwsh -Command "gh auth token"',
        "cmd /c gh pr merge 1",
        "pwsh -EncodedCommand ZwBoACAAYQB1AHQAaAAgAHQAbwBrAGUAbgA=",
        "echo 'gh auth token' | bash",
    ],
)
def test_no_role_is_exempt(example_repo: Path, role: str, command: str) -> None:
    """The blocks hold for every role in the project's roles table."""
    allowed, _ = _decide(role, command, example_repo)
    assert not allowed
