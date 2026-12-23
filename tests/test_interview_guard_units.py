"""The other ways of creating an issue that a terminal interview must refuse, and the help text."""

import io
from pathlib import Path

import pytest

from vidhi.cli.issue import run_issue
from vidhi.core.interview_guard import interview_refusal


@pytest.mark.parametrize(
    "command",
    [
        "gh issue -R acme/example create --title x",
        "gh issue --repo acme/example new --title x",
        "gh issue --repo=acme/example create --title x",
        "gh api repos/$REPO/issues -f title=a",
        'gh api "repos/${REPO}/issues" -f title=a',
        "gh api graphql --input - <<EOF\n"
        '{"query": "mutation { createIssue(input: {}) { issue { id } } }"}\nEOF',
        "gh api graphql -F query=@- <<'EOF'\nmutation { createIssue(input: {}) { a } }\nEOF",
    ],
)
def test_other_ways_of_creating_an_issue_are_refused(command: str) -> None:
    """Options before the word, a repository in a variable and a text block change nothing."""
    assert interview_refusal("Bash", {"command": command}) is not None


@pytest.mark.parametrize(
    "command",
    [
        "gh issue -R acme/example list --search create",
        "gh issue --repo acme/example view 7",
        "gh api repos/$REPO/issues",
        "gh api repos/$REPO/issues/7/comments -f body=hello",
        "uv run harness-issue create --title x <<EOF\nThe createIssue call fails.\nEOF",
        "gh issue comment 7 --body-file - <<EOF\nThe createIssue call fails.\nEOF",
    ],
)
def test_reading_and_commenting_stay_allowed(command: str) -> None:
    """Refusing more ways of creating must not refuse the rest of the interview's work."""
    assert interview_refusal("Bash", {"command": command}) is None


@pytest.mark.parametrize(
    ("tool", "command"),
    [
        (
            "Bash",
            "echo 'mutation { createIssue(input: {}) { a } }' | gh api graphql -F query=@-",
        ),
        (
            "Bash",
            "gh api graphql -F query=@- <<<'mutation { createIssue(input: {}) { a } }'",
        ),
        (
            "PowerShell",
            "'mutation { createIssue(input: {}) { a } }' | gh api graphql -F query=@-",
        ),
    ],
    ids=["bash-pipe", "bash-here-string", "powershell-pipe"],
)
def test_a_create_query_fed_to_graphql_is_refused(tool: str, command: str) -> None:
    """A query piped or passed into the GraphQL call opens an issue that would not be counted."""
    assert interview_refusal(tool, {"command": command}) is not None


def test_a_create_query_piped_inside_a_shell_is_refused() -> None:
    """A pipe written inside a shell's inline code is read the same way."""
    command = 'bash -c "echo createIssue | gh api graphql -F query=@-"'

    assert interview_refusal("Bash", {"command": command}) is not None


@pytest.mark.parametrize(
    "command",
    [
        "echo 'mutation { createIssue(input: {}) { a } }' | bash -c 'gh api graphql -F query=@-'",
        "cat <<EOF | bash -c 'gh api graphql -F query=@-'\nmutation { createIssue }\nEOF",
        "'mutation { createIssue }' | pwsh -Command \"gh api graphql -F query=@-\"",
        "echo 'mutation { createIssue }' | eval 'gh api graphql -F query=@-'",
        "echo 'mutation { createIssue }' | gh api /graphql -F query=@-",
    ],
    ids=["bash-inline", "heredoc-inline", "pwsh-inline", "eval", "leading-slash"],
)
def test_a_create_query_fed_from_outside_is_refused(command: str) -> None:
    """The query may sit outside the inner shell, and the address may start with a slash."""
    assert interview_refusal("Bash", {"command": command}) is not None


@pytest.mark.parametrize(
    "command",
    [
        'cat <<END | "$GH" api graphql -F query=@-\nmutation { createIssue }\nEND',
        "echo 'mutation { createIssue }' | ${GH} api graphql -F query=@-",
    ],
    ids=["quoted-variable", "braced-variable"],
)
def test_a_create_query_sent_by_gh_named_in_a_variable_is_refused(command: str) -> None:
    """A variable in front of `api` may hold gh, so it is treated as gh."""
    assert interview_refusal("Bash", {"command": command}) is not None


def test_a_search_that_names_the_words_stays_allowed() -> None:
    """A command that never runs gh cannot open an issue."""
    command = "grep -rn createIssue api graphql"

    assert interview_refusal("Bash", {"command": command}) is None


def test_asking_for_help_says_nothing_failed(tmp_path: Path) -> None:
    """Help ends well, so no line says the issue was not created."""
    outcome = run_issue(
        ["create", "--help"],
        stdin=io.StringIO(),
        environ={},
        folder=tmp_path,
        client=lambda project, token: pytest.fail("help must not reach GitHub"),
    )

    assert outcome.code == 0
    assert outcome.lines == []
