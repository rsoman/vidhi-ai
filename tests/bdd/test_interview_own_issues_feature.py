"""Steps for the interview's own issues. A stand-in Claude Code runs the real create command
against a fake GitHub, so the interview's account is written the way a real run writes it.
"""

import io
import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.test_interview_usage import GOOD, _fields, _numbers, _pr, _rows
from tests.test_run_ran_by import OWNER_ENV, BusyGitHub, create_through_command
from vidhi.cli import hook
from vidhi.core.github import GitHubError
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project
from vidhi.services.interactive_step import InteractiveRun, run_interactive_step

from ..conftest import issue_body

scenarios("interview_own_issues.feature")

ACCOUNT = "VIDHI_ISSUE_ACCOUNT"
ISSUES = "https://github.com/acme/example/issues"
HOLDS = (100, 7, 200, 50, "0.5000")
FAILURES = {
    "a dropped connection": GitHubError("Could not reach GitHub for issues: ConnectError"),
    "a 422 answer": GitHubError("GitHub answered 422 for issues", status=422),
    "a 500 answer": GitHubError("GitHub answered 500 for issues", status=500),
}

Action = Callable[[dict[str, str]], None]


class TeamGitHub(BusyGitHub):
    """The team's GitHub: each request gets the next answer, and some issues refuse comments."""

    def __init__(self) -> None:
        """Start with no answers ready and every comment accepted."""
        super().__init__()
        self.answers: list[int | GitHubError] = []
        self.refusing: set[int] = set()

    def create_issue(
        self, title: str, body: str, labels: list[str], milestone: int | None = None
    ) -> int:
        """Give the next number, or fail the way the next answer says."""
        self.created.append((title, body, labels, milestone))
        answer = self.answers.pop(0)
        if isinstance(answer, GitHubError):
            raise answer
        return answer

    def create_comment(self, pr: int, body: str) -> int:
        """Post a comment, unless this issue refuses it."""
        self.fail = pr in self.refusing
        return super().create_comment(pr, body)


@dataclass
class Interview:
    """One interview: what the stand-in session does, and what came of it."""

    folder: Path
    team: TeamGitHub = field(default_factory=TeamGitHub)
    actions: list[Action] = field(default_factory=list[Action])
    reports: bool = True
    code: int = 0
    commands: list[Outcome] = field(default_factory=list[Outcome])
    account_at_start: str = ""
    sign_in_fails: bool = False
    outcome: Outcome = field(default_factory=Outcome)

    def printed(self) -> list[str]:
        """Every line the step printed."""
        return [line.text for line in self.outcome.lines]

    def records(self) -> dict[int, str]:
        """The record posted on each issue."""
        return dict(self.team.posted)

    def create(self, env: dict[str, str], extra: tuple[str, ...] = ()) -> None:
        """Ask the command for one issue and keep what it said."""
        self.commands.append(create_through_command(env, self.folder, self.team, extra=extra))

    def session(self, env: dict[str, str]) -> None:
        """What the stand-in Claude Code does during the interview."""
        if ACCOUNT in env:
            self.account_at_start = Path(env[ACCOUNT]).read_text(encoding="utf-8")
        for action in self.actions:
            action(env)
        if self.reports:
            GOOD(env)


@pytest.fixture
def interview(example_repo: Path) -> Interview:
    """A fresh interview in the example project."""
    return Interview(example_repo)


def _numbers_in(text: str) -> list[int]:
    """The issue numbers written as "41, 43"."""
    return [int(word) for word in text.split(",")]


# What happens during the interview


@given(parsers.parse('GitHub will give the interview the issues "{numbers}"'))
def creates(interview: Interview, numbers: str) -> None:
    """The session creates one issue for each number."""
    for number in _numbers_in(numbers):
        interview.team.answers.append(number)
        interview.actions.append(interview.create)


@given(
    parsers.parse(
        'GitHub will give the interview the issues "{number:d}" with two labels and a milestone'
    )
)
def creates_with_everything(interview: Interview, number: int) -> None:
    """The session creates an issue with a second label and a milestone."""
    interview.team.answers.append(number)
    extra = ("--label", "cli", "--milestone", "2")
    interview.actions.append(lambda env: interview.create(env, extra))


@given("the owner's sign-in cannot be read")
def sign_in_fails(interview: Interview) -> None:
    """GitHub will not say who the owner is."""
    interview.sign_in_fails = True


@given(parsers.parse('another run opens the issues "{numbers}" during the interview'))
def others_open(interview: Interview, numbers: str) -> None:
    """Issues this interview did not create appear on GitHub."""
    interview.team.others = BusyGitHub(others=tuple(_numbers_in(numbers))).others


@given(parsers.parse("a request to create an issue gets {answer}"))
def request_fails(interview: Interview, answer: str) -> None:
    """The session asks for an issue and no number comes back."""
    interview.team.answers.append(FAILURES[answer])
    interview.actions.append(interview.create)


def _account(env: dict[str, str]) -> Path:
    """The account file, which Claude Code must have been given."""
    assert ACCOUNT in env, "Claude Code was given no account of the interview"
    return Path(env[ACCOUNT])


@given(parsers.parse("the account of the interview is then {damage}"))
def damaged(interview: Interview, damage: str) -> None:
    """The account is lost or spoiled after the requests made so far."""

    def spoil(env: dict[str, str]) -> None:
        """Damage the account file in the way the scenario names."""
        path = _account(env)
        match damage:
            case "deleted":
                path.unlink()
            case "emptied":
                path.write_text("", encoding="utf-8")
            case "garbled":
                path.write_text("not an account\n", encoding="utf-8")
            case "left without its opening line":
                lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
                path.write_text("".join(lines[1:]), encoding="utf-8")
            case "given an issue that was never asked for":
                line = {"event": "created", "ask": "never-asked", "number": 99}
                with path.open("a", encoding="utf-8") as account:
                    account.write(json.dumps(line) + "\n")
            case "garbled but keeps the unanswered request" | "given a line that cannot be read":
                with path.open("a", encoding="utf-8") as account:
                    account.write("not an account\n")
            case _:
                raise ValueError(damage)

    interview.actions.append(spoil)


@given("the account of the interview cannot be written")
def cannot_be_written(interview: Interview) -> None:
    """A folder takes the account's place before the issue is created."""

    def block(env: dict[str, str]) -> None:
        """Put a folder where the account file was, so nothing can be written."""
        path = _account(env)
        path.unlink()
        path.mkdir()

    interview.actions.insert(0, block)


@given(parsers.parse("the command is asked to create an issue with {problem}"))
def refused_before_sending(interview: Interview, problem: str, tmp_path: Path) -> None:
    """The session asks for an issue the command must refuse before sending it."""

    def ask(env: dict[str, str]) -> None:
        """Run the create command with the problem the scenario names."""
        folder, title, settings = interview.folder, "Save a lesson", dict(env)
        match problem:
            case "an empty title":
                title = "  "
            case "no GitHub token":
                settings = {k: v for k, v in env.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")}
            case "bad project settings":
                folder = tmp_path / "broken"
                shutil.copytree(interview.folder / ".harness", folder / ".harness")
                (folder / ".harness" / "project.toml").write_text("not = [", encoding="utf-8")
            case _:
                raise ValueError(problem)
        interview.commands.append(
            create_through_command(settings, folder, interview.team, title=title)
        )

    interview.actions.append(ask)


@given("Claude Code reports no usage")
def no_usage(interview: Interview) -> None:
    """The session sends no token or cost report."""
    interview.reports = False


@given(parsers.parse("Claude Code ends with exit code {code:d}"))
def ends_with(interview: Interview, code: int) -> None:
    """The session ends with this exit code."""
    interview.code = code


@given(parsers.parse("posting a record on the issue {number:d} fails"))
def refuses_record(interview: Interview, number: int) -> None:
    """GitHub refuses the comment on this issue."""
    interview.team.refusing.add(number)


@when("the interview runs")
def runs(interview: Interview, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the issue step with the stand-in session and fake GitHub."""
    owner = BusyGitHub()
    owner.viewer = "the-owner"
    if interview.sign_in_fails:

        def refuse() -> str:
            """Answer the way GitHub does when the sign-in cannot be read."""
            raise GitHubError("GitHub answered 401 for user", status=401)

        monkeypatch.setattr(owner, "viewer_login", refuse)

    def claude(_command: list[str], env: dict[str, str]) -> int:
        """Stand in for Claude Code: do the scenario's actions and end."""
        interview.session(env)
        return interview.code

    def client(_project: Project, token: str) -> Any:
        """Give the owner's GitHub for the owner's token, else the team's."""
        return owner if token == OWNER_ENV["GITHUB_TOKEN"] else interview.team

    interview.outcome = run_interactive_step(
        "issue",
        "let learners save a lesson",
        short=False,
        run=InteractiveRun(
            claude, interactive=True, folder=interview.folder, environ=OWNER_ENV, client=client
        ),
    )


# Records


@then(parsers.parse('only the issues "{numbers}" get a run record'))
def only_these(interview: Interview, numbers: str) -> None:
    """One record on each of these issues and none elsewhere."""
    assert sorted(number for number, _ in interview.team.posted) == _numbers_in(numbers)


@then("no run record is posted")
def none_posted(interview: Interview) -> None:
    """Nothing was commented anywhere."""
    assert interview.team.posted == []


@then(parsers.parse("the issue {number:d} holds the tokens and cost"))
def holds(interview: Interview, number: int) -> None:
    """This record has the numbers."""
    assert _numbers(interview.records()[number]) == HOLDS


@then(
    parsers.parse(
        'the records on the issues "{numbers}" name the issue {holder:d} and hold nothing'
    )
)
def point_to(interview: Interview, numbers: str, holder: int) -> None:
    """These records name the holder and have no numbers."""
    for number in _numbers_in(numbers):
        body = interview.records()[number]
        assert _fields(body)["usage_on"] == str(holder)
        assert _numbers(body) == (None,) * 5


@then("the weekly file gets nothing from the interview")
def weekly_empty(interview: Interview, tmp_path: Path) -> None:
    """No tokens, no cost and no run with unknown usage."""
    bodies = [body for _, body in interview.team.posted]
    [row] = _rows(tmp_path, _pr(7, bodies))
    assert row["tokens_po"] == row["est_usd_total"] == ""
    assert row["runs_usage_unknown"] == "0"
    assert row["ai_runs"] == "0"


@then(parsers.parse('the record on the issue {number:d} says who ran is "{who}"'))
def ran_by(interview: Interview, number: int, who: str) -> None:
    """This record names who ran the interview."""
    assert _fields(interview.records()[number])["ran_by"] == who


# The command


@then("GitHub got the title, the body, both labels and the milestone")
def got_everything(interview: Interview) -> None:
    """Nothing given to the command was lost or changed."""
    [(title, body, labels, milestone)] = interview.team.created
    assert (title, body.strip()) == ("Save a lesson", issue_body("Learners can save a lesson."))
    assert (labels, milestone) == (["feature", "cli"], 2)


@then("the command used the team's token")
def team_token(interview: Interview) -> None:
    """The issue was opened as the team, never as the owner."""
    assert interview.team.tokens == [OWNER_ENV["VIDHI_AGENT_TOKEN"]]


@then("Claude Code was given an opened account of the interview")
def opened(interview: Interview) -> None:
    """The account existed, with its first line, before the session did anything."""
    assert json.loads(interview.account_at_start.splitlines()[0]) == {"event": "open"}


@then(parsers.parse("the command reported the issue {number:d} with its link"))
def reported(interview: Interview, number: int) -> None:
    """The command ended well and printed the number and link."""
    said = [command for command in interview.commands if f"{ISSUES}/{number}" in command.stdout]
    assert [command.code for command in said] == [0]


@then(
    parsers.parse('the command said to check the issue list before trying again, naming "{what}"')
)
def check_the_list(interview: Interview, what: str) -> None:
    """The command failed, said what went wrong and what to check."""
    [command] = interview.commands
    assert command.code != 0
    assert what in command.stderr
    assert "issue list" in command.stderr


@then("the command said the issue was not created")
def not_created(interview: Interview) -> None:
    """The command failed and said nothing was created."""
    [command] = interview.commands
    assert command.code != 0
    assert "not created" in command.stderr


@then("no request was sent to GitHub")
def no_request(interview: Interview) -> None:
    """GitHub was never asked."""
    assert interview.team.created == []


# The terminal


def _one_line(interview: Interview, words: str) -> str:
    """The only printed line holding these words."""
    [line] = [line for line in interview.printed() if words in line]
    return line


@then("one line says it could not tell which issues it created", target_fixture="line")
def could_not_tell(interview: Interview) -> str:
    """The one line for an interview that knows none of its issues."""
    line = _one_line(interview, "could not tell which issues it created")
    assert "No run record was posted" in line
    assert "tokens and cost are unknown" in line
    assert ISSUES in line
    return line


@then("one line says an issue may be without a run record", target_fixture="line")
def may_be_without(interview: Interview) -> str:
    """The one line for an interview that knows some of its issues."""
    line = _one_line(interview, "may be without a run record")
    assert ISSUES in line
    return line


@then(parsers.parse('that line gives the reason "{reason}"'))
def gives(line: str, reason: str) -> None:
    """The reason is in that line."""
    assert reason in line


@then("no other line says anything is unknown")
def one_unknown(interview: Interview) -> None:
    """The unknown numbers are reported once."""
    assert len([line for line in interview.printed() if "unknown" in line]) == 1


@then(parsers.parse('that line does not give the reason "{reason}"'))
def does_not_give(line: str, reason: str) -> None:
    """The reason is left out of that line."""
    assert reason not in line


@then("no line says run records were posted")
def no_closing_line(interview: Interview) -> None:
    """Nothing claims a record that is not there."""
    assert not [line for line in interview.printed() if "Run records posted" in line]


@then(parsers.parse('the terminal says "{words}"'))
def says(interview: Interview, words: str) -> None:
    """These words were printed."""
    assert words in "\n".join(interview.printed())


@then(parsers.parse("the closing line does not name the issue {number:d}"))
def left_out(interview: Interview, number: int) -> None:
    """The list of recorded issues leaves this one out."""
    assert str(number) not in _one_line(interview, "posted on issue")


@then(parsers.parse("the step ends with exit code {code:d}"))
def exit_code(interview: Interview, code: int) -> None:
    """The step's result."""
    assert interview.outcome.code == code


# The guard


@dataclass
class Call:
    """One tool call put to the guard, and the exit code it gave."""

    tool: str = ""
    command: str = ""
    code: int = -1


def _ask_guard(tool: str, command: str, monkeypatch: pytest.MonkeyPatch) -> int:
    """Run the guard's hook on one tool call and return its exit code (0 allows, 2 blocks)."""
    tool_input = {"title": command} if tool.startswith("mcp__") else {"command": command}
    event = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(event)))
    with pytest.raises(SystemExit) as ended:
        hook.main()
    return int(str(ended.value.code))


@given("a terminal interview is running as the product owner", target_fixture="call")
def terminal_interview(example_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Call:
    """The settings the guard sees during a terminal interview."""
    monkeypatch.setenv("HARNESS_ROLE", "product-owner")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(example_repo))
    monkeypatch.setenv(ACCOUNT, str(tmp_path / "account.jsonl"))
    return Call()


@when(parsers.parse('it calls the "{tool}" tool with: {command}'))
def calls(call: Call, tool: str, command: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Put the call to the guard."""
    call.tool, call.command = tool, command
    call.code = _ask_guard(tool, command, monkeypatch)


@then("the guard refuses the call")
def refused(call: Call) -> None:
    """The call was blocked."""
    assert call.code == 2


@then("the guard allows the call")
def allowed(call: Call) -> None:
    """The call was let through."""
    assert call.code == 0


@then("commenting, searching, listing and the harness command are still allowed")
def still_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The interview can still do the rest of its work."""
    for command in (
        "gh api repos/acme/example/issues/7/comments -f body=hello",
        "gh api -X GET search/issues -f q='repo:acme/example is:open lesson'",
        "gh api repos/acme/example/issues",
        "uv run harness-issue create --title x --label feature <<'EOF'\nThe body.\nEOF",
    ):
        assert _ask_guard("Bash", command, monkeypatch) == 0, command


@then("outside a terminal interview the same call is allowed")
def allowed_elsewhere(call: Call, monkeypatch: pytest.MonkeyPatch) -> None:
    """Runs on GitHub still create issues the old way."""
    monkeypatch.delenv(ACCOUNT)
    assert _ask_guard(call.tool, call.command, monkeypatch) == 0
