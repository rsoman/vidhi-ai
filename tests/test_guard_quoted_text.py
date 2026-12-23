"""The guard reads quotes as the shell does: text goes through, commands do not (spec 051)."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from vidhi.core.guard import OWNER_ONLY_GATE, UNREADABLE_INLINE, decide
from vidhi.core.project import load_project

ROLES = ("product-owner", "engineer", "lead-engineer", "qa")
MERGE = "gh pr merge 1"
TEXT_HINT = "Pass text in single quotes, or in a heredoc whose marker is in quotes (<<'EOF')."
TEXT = 'Use the "x" flag; see a & b > c | d\nand `run this` or $(that)'
HARNESS = 'uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger add 7'
# Commands that only pass text on, up to where the text goes.
PASS_ON = (
    "gh pr comment 7 --body",
    "gh pr create --title x --body",
    "git commit -m",
    "git tag -a v1 -m",
    "harness-ledger move 7 R1 accepted --reply",
    "uv run harness-ledger move 7 R1 accepted --reply",
    "echo",
    "printf",
)


def _decide(root: Path, command: str, role: str = "engineer") -> tuple[bool, str]:
    """Ask the guard about one shell command; return whether it is allowed and why not."""
    decision = decide(role, "Bash", {"command": command}, load_project(root))
    return decision.allowed, decision.reason


@pytest.mark.spec051_AC8
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("start", PASS_ON)
def test_single_quoted_text_goes_through(example_repo: Path, start: str, role: str) -> None:
    assert _decide(example_repo, f"{start} '{TEXT}'", role) == (True, "")


@pytest.mark.spec051_AC8
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize(
    "start", ["gh pr comment 7 --body-file -", HARNESS, "git commit -F -", "cat > /tmp/body.md"]
)
@pytest.mark.parametrize("marker", ["'EOF'", '"EOF"'])
def test_text_in_a_quoted_heredoc_goes_through(
    example_repo: Path, start: str, marker: str, role: str
) -> None:
    command = f"{start} <<{marker}\n{TEXT}\nIt's fine\nEOF"
    assert _decide(example_repo, command, role) == (True, "")


@pytest.mark.spec051_AC8
def test_a_command_after_the_text_is_still_checked(example_repo: Path) -> None:
    for command in (f"echo '{TEXT}' && {MERGE}", f"cat <<'EOF'\n{TEXT}\nEOF\n{MERGE}"):
        assert _decide(example_repo, command) == (False, OWNER_ONLY_GATE)


@pytest.mark.spec051_AC9
@pytest.mark.parametrize(
    "command",
    [
        'gh pr comment 7 --body "see `run`"',
        'gh pr comment 7 --body "see $(run)"',
        "gh pr comment 7 --body see`run`",
        "cat <<EOF\nsee `run`\nEOF",
        "cat <<EOF\nsee $(run)\nEOF",
        # The quoted part is text, the rest is not.
        "echo 'a'`run`'b'",
        "echo \"it's\" `run` 'x'",
        # A quote with a backslash in front starts nothing.
        r"echo \'`run`\'",
        "echo $'a\\'`run`'",
        "echo 'never closed `run`",
        "echo '`run`' \"never closed",
        "# it's a note\necho `run` 'x'",
        # Quotes inside quotes inside a variable's default.
        'echo "${x:-"\'`run`\'"}"',
        # Not a program that only passes text on.
        "python3 count.py '`run`'",
        "ssh host '`run`'",
        "env echo '`run`'",
        "echo() { sh; }; echo '`run`'",
        "bash -c >& echo '`run`'",
    ],
)
def test_substitution_the_shell_could_run_stays_blocked(example_repo: Path, command: str) -> None:
    allowed, _ = _decide(example_repo, command)
    assert not allowed


@pytest.mark.spec051_AC10
@pytest.mark.parametrize(
    ("command", "reason"),
    [
        ("gh pr comment 7 --body '/approve-spec `x`'", "owner command"),
        ("gh pr comment 7 --body-file - <<'EOF'\n/approve-spec `x`\nEOF", "owner command"),
        ("cat <<'EOF'\nsee config/credentials.json `x`\nEOF", "secret"),
        ("echo 'HARNESS_ROLE=qa; `x`'", "HARNESS_ROLE"),
        ("echo 'GH_TOKEN=x; y'", "sign in"),
        (f"bash -c '{MERGE}; true'", ""),
        (f"bash -c '{MERGE}'", OWNER_ONLY_GATE),
        (f"bash <<'EOF'\n{MERGE}\nEOF", UNREADABLE_INLINE),
        (f"echo '{MERGE}; true' | bash", UNREADABLE_INLINE),
        (f"bash <(echo '{MERGE}')", UNREADABLE_INLINE),
        ("< .env cat", "secret"),
        (f"cat <<'EOF' | bash\n{MERGE}\nEOF", UNREADABLE_INLINE),
        ("python3 -c 'import os; os.remove(\"x\")'", "parse"),
        ("gh api graphql -f query='mutation { a; mergePullRequest }'", OWNER_ONLY_GATE),
        ("echo 'a; b' > .harness/x.toml", ".harness"),
    ],
)
def test_the_other_checks_still_read_the_text(
    example_repo: Path, command: str, reason: str
) -> None:
    allowed, why = _decide(example_repo, command)
    assert not allowed
    assert reason in why


@pytest.mark.spec051_AC11
def test_the_reason_says_how_to_pass_the_text(example_repo: Path) -> None:
    _, reason = _decide(example_repo, 'gh pr comment 7 --body "see `run`"')
    assert reason == f"Command substitution ($(...) or backticks) is blocked. {TEXT_HINT}"


# Ways to write a command so that the shell still runs it. {0} is the command.
HIDING_PLACES = (
    'echo "<<X"\n{0}',
    "echo '<<X'\n{0}",
    "# <<X\n{0}",
    "echo a\\<<X\n{0}",
    "echo done # <<X\n{0}",
    "((a=1<<2))\n{0}\n2",
    "cat <<E'O'F\ntext\nEOF\n{0}\nE",
    "cat <<EOF\ntext\nEO\\\nF\n{0}\nEOF",
    "cat <<X \\\n && {0}\nX",
    "echo <<X 'a\nb' && {0}\nX",
    "eval '{0}'",
    "eval {0}",
    "({0})",
    "{{ {0}; }}",
    "! {0}",
    "if true; then {0}; fi",
    "for i in 1; do {0}; done",
    "while {0}; do break; done",
    "timeout 5 {0}",
    "2>/dev/null {0}",
    "2> /dev/null {0}",
    "<<<x {0}",
    "timeout 5 <<<x {0}",
    "2>/dev/null</dev/null {0}",
    "cat <({0})",
    "f() {{ {0}; }}; f",
    "case x in x) {0};; esac",
    "{0} \\\n",
    "git -c alias.x='!{0}' x",
    "git -c Alias.x='!{0}' x",
    "bash -c \"eval '{0}'\"",
)


@pytest.mark.spec051_AC13
@pytest.mark.parametrize("place", HIDING_PLACES)
@pytest.mark.parametrize(
    ("command", "reason"),
    [
        (MERGE, OWNER_ONLY_GATE),
        ("gh pr review 1 --approve", OWNER_ONLY_GATE),
        ("rm .harness/project.toml", ".harness"),
    ],
)
def test_a_blocked_command_stays_blocked_however_it_is_written(
    example_repo: Path, place: str, command: str, reason: str
) -> None:
    written = place.format(command)
    allowed, why = _decide(example_repo, written)
    assert not allowed, written
    if "<<" not in place:
        assert reason in why


@pytest.mark.spec051_AC13
@pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="needs bash")
@pytest.mark.parametrize("place", HIDING_PLACES)
def test_the_shell_does_run_the_hidden_command(tmp_path: Path, place: str) -> None:
    """The cases above are real: with a harmless program in its place, the command runs."""
    script = place.format("printf %s RAN")
    ran = subprocess.run(
        ["bash", "-c", script], cwd=tmp_path, capture_output=True, text=True, check=False
    )
    assert "RAN" in ran.stdout, ran.stderr


@pytest.mark.spec051_AC13
@pytest.mark.parametrize(
    "command",
    [
        "git -c alias.x='!gh pr' x merge 1",
        "git -c alias.x='push origin main' x",
        f"git config alias.x '!{MERGE}'",
        f"git config --global alias.x '!{MERGE}'",
        f"gh alias set x '!{MERGE}'",
        "gh alias set x 'pr merge'",
    ],
)
def test_an_alias_does_not_hide_a_command(example_repo: Path, command: str) -> None:
    assert _decide(example_repo, command) == (False, OWNER_ONLY_GATE)


@pytest.mark.spec051_AC13
@pytest.mark.parametrize(
    "command",
    [
        "git -c alias.st=status st",
        "git config alias.co checkout",
        "eval 'ls src'",
        "(cd src && ls)",
        "if true; then ls; fi",
        "cat <<'EOF' > /tmp/a.md && ls\nx\nEOF",
        "cat <<A <<B\n1\nA\n2\nB",
        "grep -c x <<< 'a << b'",
        "timeout 60 uv run pytest -q",
    ],
)
def test_ordinary_commands_still_go_through(example_repo: Path, command: str) -> None:
    assert _decide(example_repo, command) == (True, "")
