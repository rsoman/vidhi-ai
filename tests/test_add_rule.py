"""An approver's /add-rule opens a small pull request that only adds one blocking rule."""

import re
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import pytest

from tests.conftest import write_settings
from tests.fakes import BOT, FakeGitHub
from vidhi.adapters.github_rules import RuleClient
from vidhi.core.box_commands import TAKES_INPUT, runs_outside
from vidhi.core.commands import ADD_RULE, is_command
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHubError, Issue, LabelEvent, PullRequest
from vidhi.core.guard import OWNER_COMMAND
from vidhi.core.interview import InterviewEvent, Move, next_interview_move
from vidhi.core.onboarding import Move as OnboardingMove
from vidhi.core.onboarding import next_onboarding_move
from vidhi.core.project import load_project
from vidhi.core.rule_request import RuleRequest, is_rule_change, read_request, target_file
from vidhi.services.add_rule import add_rule, suggest_rule
from vidhi.services.review import decide

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules"
OWNER = "the-owner"
STACK = ("python", "go")


@dataclass
class RuleFake(FakeGitHub):
    """FakeGitHub with branches and new pull requests."""

    branches: dict[str, str] = field(default_factory=dict[str, str])
    opened: list[tuple[str, str, str, str, bool]] = field(
        default_factory=list[tuple[str, str, str, str, bool]]
    )
    refuse_pulls: bool = False

    def default_branch(self) -> str:
        """The default branch."""
        return "main"

    def branch_head(self, branch: str) -> str:
        """The newest commit of a branch."""
        return "main000"

    def create_branch(self, branch: str, sha: str) -> None:
        """Remember a new branch."""
        self.branches[branch] = sha

    def open_rule_pulls(self) -> list[tuple[int, str]]:
        """The number and branch of each open rule pull request."""
        return [(n, pull[2]) for n, pull in enumerate(self.opened, 50)]

    def changed_files(self, pr: int) -> list[str]:
        """The files of one opened pull request."""
        branch = self.opened[pr - 50][2]
        return [path for name, _, files, _ in self.commits if name == branch for path in files]

    def create_pull(
        self, title: str, body: str, head: str, base: str, *, draft: bool = True
    ) -> int:
        """Remember a new pull request."""
        if self.refuse_pulls:
            raise GitHubError("GitHub answered 403 for /repos/acme/example/pulls")
        self.opened.append((title, body, head, base, draft))
        return 49 + len(self.opened)


def _context(tmp_path: Path, github: RuleFake) -> PrContext[RuleFake]:
    """A project that lists Python and Go."""
    write_settings(tmp_path)
    path = tmp_path / ".harness" / "project.toml"
    text = re.sub(r"(?m)^stack = .*$", "", path.read_text("utf-8")).replace("[rules]\n", "")
    path.write_text(f'{text}\n[rules]\nstack = ["python", "go"]\n', encoding="utf-8")
    return PrContext(load_project(tmp_path), github, frozenset({OWNER}), frozenset({OWNER, BOT}))


def _run(tmp_path: Path, github: RuleFake, body: str, author: str = OWNER) -> str:
    """Run one command and return the reply."""
    context = _context(tmp_path, github)
    add_rule(context, 7, Comment(1, body, author), generic_dir=RULES)
    return github.stored[-1].body


def _added(github: RuleFake) -> tuple[str, str]:
    """The one file of the one commit, and its text."""
    [(_, parent, files, _)] = github.commits
    assert parent == "main000"
    [(path, text)] = files.items()
    return path, text


@pytest.mark.spec082_AC10
def test_an_approvers_command_opens_a_pull_request_with_one_line(tmp_path: Path) -> None:
    """An approvers command opens a pull request with one line."""
    github = RuleFake()
    reply = _run(tmp_path, github, "/add-rule python Keep checks in the service.")
    assert "Rule added in #50. Merge it to make it count." in reply
    assert _added(github) == (
        ".harness/rules/stack/python.extra.md",
        "- **B** Keep checks in the service.\n",
    )
    [(_, _, head, base, draft)] = github.opened
    assert head.startswith("vidhi/add-rule-")
    assert (base, draft) == ("main", False)
    assert github.branches == {head: "main000"}
    assert "Keep checks" not in github.commits[0][3]


@pytest.mark.spec082_AC10
def test_an_added_line_keeps_what_the_file_holds(tmp_path: Path) -> None:
    """An added line keeps what the file holds."""
    github = RuleFake(contents={".harness/rules/stack/python.extra.md": "- **N** Old."})
    _run(tmp_path, github, "/add-rule python New one.")
    assert _added(github)[1] == "- **N** Old.\n- **B** New one.\n"


@pytest.mark.spec082_AC10
@pytest.mark.parametrize(
    ("technology", "held", "path"),
    [
        ("all", {}, ".harness/rules/core/architecture.extra.md"),
        (
            "python",
            {".harness/rules/stack/python.md": "Mine.\n"},
            ".harness/rules/stack/python.md",
        ),
        ("go", {}, ".harness/rules/stack/go.md"),
        ("go", {".harness/rules/stack/go.md": "Go.\n"}, ".harness/rules/stack/go.md"),
    ],
)
def test_the_line_goes_where_the_rule_lives(
    tmp_path: Path, technology: str, held: dict[str, str], path: str
) -> None:
    """The line goes where the rule lives."""
    github = RuleFake(contents=dict(held))
    _run(tmp_path, github, f"/add-rule {technology} Keep it small.")
    assert _added(github)[0] == path


@pytest.mark.spec082_AC10
@pytest.mark.parametrize("author", ["mallory", BOT])
def test_a_command_from_someone_else_is_ignored(tmp_path: Path, author: str) -> None:
    """A command from someone else is ignored."""
    github = RuleFake()
    reply = _run(tmp_path, github, "/add-rule python X.", author)
    assert "`/add-rule` from" in reply and "was ignored: not an approver." in reply
    assert github.commits == [] and github.opened == []


@pytest.mark.spec082_AC10
def test_a_comment_that_is_not_the_command_gets_nothing(tmp_path: Path) -> None:
    """A comment that is not the command gets nothing."""
    github = RuleFake()
    context = _context(tmp_path, github)
    add_rule(context, 7, Comment(1, "Please /add-rule python X.", OWNER), generic_dir=RULES)
    assert github.stored == [] and github.opened == []


@pytest.mark.spec082_AC11
@pytest.mark.parametrize(
    ("body", "why"),
    [
        ("/add-rule", "Write it as"),
        ("/add-rule python", "Write it as"),
        ("/add-rule python " + "x" * 301, "over 300 characters"),
        ("/add-rule python One.\nTwo.", "one line"),
        ("/add-rule python Bad\u200bword.", "hidden characters"),
        ("/add-rule python Bad <!-- word -->", "hidden characters"),
        (
            "/add-rule golang X.",
            "`golang` is not a technology of this project. Use one of: python, go, all.",
        ),
    ],
)
def test_a_bad_command_is_refused_with_the_reason(tmp_path: Path, body: str, why: str) -> None:
    """A bad command is refused with the reason."""
    github = RuleFake()
    reply = _run(tmp_path, github, body)
    assert "The rule was not added: " in reply and why in reply
    assert github.commits == [] and github.opened == []


@pytest.mark.spec082_AC11
def test_a_rule_that_is_already_there_is_refused(tmp_path: Path) -> None:
    """A rule that is already there is refused."""
    github = RuleFake(contents={".harness/rules/stack/python.extra.md": "- **B** X.\n"})
    assert "already there" in _run(tmp_path, github, "/add-rule python X.")
    assert github.commits == []


@pytest.mark.spec082_AC11
def test_a_rule_that_already_waits_is_refused(tmp_path: Path) -> None:
    """A rule that already waits is refused."""
    github = RuleFake()
    _run(tmp_path, github, "/add-rule python X.")
    reply = _run(tmp_path, github, "/add-rule python X.")
    assert "already waits in #50" in reply
    assert len(github.opened) == 1


@pytest.mark.spec082_AC12
def test_a_failed_pull_request_shows_the_file_and_line(tmp_path: Path) -> None:
    """A failed pull request shows the file and line."""
    github = RuleFake(refuse_pulls=True)
    reply = _run(tmp_path, github, "/add-rule python X.")
    assert "The rule was not added: GitHub answered 403" in reply
    assert "Add this line to `.harness/rules/stack/python.extra.md` yourself:" in reply
    assert "- **B** X." in reply


@pytest.mark.spec082_AC13
def test_nothing_else_on_the_ticket_changes(tmp_path: Path) -> None:
    """Nothing else on the ticket changes."""
    github = RuleFake()
    _run(tmp_path, github, "/add-rule python X.")
    assert github.labels == ["owner:ai"]
    assert len(github.stored) == 1


@pytest.mark.spec082_AC13
def test_no_review_starts_on_a_rule_pull_request() -> None:
    """No review starts on a rule pull request."""
    rules = [".harness/rules/stack/python.extra.md"]
    assert is_rule_change("vidhi/add-rule-abc", rules)
    assert not is_rule_change("vidhi/add-rule-abc", [*rules, "src/a.py"])
    assert not is_rule_change("feature", rules)
    assert not is_rule_change("vidhi/add-rule-abc", [])
    pull = PullRequest(7, "h", (), head_repo="acme/example", head_ref="vidhi/add-rule-abc")
    event = {"action": "opened"}
    options = {"repository": "acme/example", "auto_review": "on", "files": rules}
    assert decide("pull_request_target", event, pull, **options).action == "skip"
    assert decide("workflow_dispatch", {}, pull, **options).action == "review"


@pytest.mark.spec082_AC9
def test_the_suggestion_is_not_a_command(tmp_path: Path) -> None:
    """The suggestion is not a command."""
    github = RuleFake()
    context = _context(tmp_path, github)
    suggest_rule(context.project, github, 7, "python", "Keep checks in the service.")
    body = github.stored[-1].body
    assert "/add-rule python Keep checks in the service." in body
    assert not is_command(body, ADD_RULE.word)
    assert OWNER_COMMAND.search("/add-rule python X.")


@pytest.mark.spec082_AC9
@pytest.mark.parametrize(
    ("technology", "text"), [("ruby", "X."), ("python", ""), ("python", "Then /approve-plan")]
)
def test_a_bad_suggestion_is_not_posted(tmp_path: Path, technology: str, text: str) -> None:
    """A bad suggestion is not posted."""
    github = RuleFake()
    context = _context(tmp_path, github)
    outcome = suggest_rule(context.project, github, 7, technology, text)
    assert outcome.code == 1 and github.stored == []


@pytest.mark.spec082_AC10
def test_the_command_is_not_an_answer_to_an_interview() -> None:
    """The command is not an answer to an interview."""
    comment = Comment(5, "/add-rule all X.", OWNER)
    for label in ("interview", "onboarding"):
        issue = Issue(1, (label,), author=OWNER)
        events = [LabelEvent("labeled", label, OWNER)]
        if label == "interview":
            move = next_interview_move(
                issue,
                [],
                InterviewEvent(comment),
                label_events=events,
                approvers=frozenset({OWNER}),
                team=frozenset({BOT}),
                project="example",
            )
            assert move is Move.NOTHING
        else:
            onboarding = next_onboarding_move(
                issue, comment, label_events=events, approvers=frozenset({OWNER})
            )
            assert onboarding is OnboardingMove.NOTHING


@pytest.mark.spec082_AC11
def test_the_request_reads_the_technology_and_the_rule() -> None:
    """The request reads the technology and the rule."""
    assert read_request("/add-rule python  Keep it. \n", STACK) == RuleRequest("python", "Keep it.")
    assert target_file("all", replaced=False, generic=True) == "core/architecture.extra.md"


@pytest.mark.spec082_AC10
def test_the_workflow_has_a_job_that_runs_no_claude() -> None:
    """The workflow has a job that runs no claude."""
    text = (ROOT / ".github" / "workflows" / "step.yml").read_text("utf-8")
    job = text.split("\n  add-rule:\n")[1].split("\n  interview:\n")[0]
    assert "harness-add-rule" in job
    assert "permission-contents: write" in job
    assert "CLAUDE" not in job and "inputs.pipeline" not in job


@pytest.mark.spec082_AC9
@pytest.mark.parametrize("skill", ["plan", "implement", "fix", "spec-answer"])
def test_the_steps_that_read_the_owner_are_told_to_suggest(skill: str) -> None:
    """The steps that read the owner are told to suggest."""
    text = " ".join((ROOT / "skills" / skill / "SKILL.md").read_text("utf-8").split())
    assert "harness-github suggest-rule" in text


@pytest.mark.spec082_AC9
def test_a_step_in_a_container_can_still_suggest() -> None:
    """A step in a container can still suggest."""
    arguments = ("suggest-rule", "7", "--technology", "python")
    assert runs_outside("harness-github", arguments)
    assert ("harness-github", "suggest-rule") in TAKES_INPUT


@pytest.mark.spec082_AC13
def test_a_second_rule_for_a_waiting_file_is_asked_to_wait(tmp_path: Path) -> None:
    """A second rule for a waiting file is asked to wait, so that neither conflicts."""
    github = RuleFake()
    _run(tmp_path, github, "/add-rule python One.")
    reply = _run(tmp_path, github, "/add-rule python Two.")
    assert "#50 already changes `.harness/rules/stack/python.extra.md`" in reply
    assert "post this again" in reply and len(github.opened) == 1
    assert "Rule added in #51." in _run(tmp_path, github, "/add-rule all Three.")


@pytest.mark.spec082_AC11
def test_a_rule_the_harness_already_has_is_refused(tmp_path: Path) -> None:
    """A rule the harness already has is refused."""
    github = RuleFake()
    line = "**N** `async` only for I/O, and nothing blocking inside an `async` function."
    text = line.removeprefix("**N** ")
    assert f"- {line}" in (RULES / "stack" / "python.md").read_text("utf-8")
    assert "already there" in _run(tmp_path, github, f"/add-rule python {text}")


@pytest.mark.spec082_AC12
def test_the_file_to_edit_by_hand_is_the_projects_own_copy(tmp_path: Path) -> None:
    """The file to edit by hand is the projects own copy."""

    class Down(RuleFake):
        """GitHub that cannot be read."""

        def open_rule_pulls(self) -> list[tuple[int, str]]:
            """Refuse."""
            raise GitHubError("GitHub rate limit reached")

    own = tmp_path / ".harness" / "rules" / "stack" / "python.md"
    own.parent.mkdir(parents=True)
    own.write_text("Mine.\n", encoding="utf-8")
    reply = _run(tmp_path, Down(), "/add-rule python X.")
    assert "`.harness/rules/stack/python.md` yourself" in reply


@pytest.mark.spec082_AC10
def test_the_real_client_makes_branches_and_lists_rule_pulls() -> None:
    """The real client makes branches and lists rule pull requests."""
    seen: list[tuple[str, str]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        """Stand in for GitHub."""
        path = request.url.path
        seen.append((request.method, path))
        if path.endswith("/git/ref/heads/main"):
            return httpx.Response(200, json={"object": {"sha": "abc"}})
        if request.method == "POST":
            return httpx.Response(422, json={})
        if path.endswith("/pulls"):
            pulls = [
                {"number": 4, "head": {"ref": "feature", "repo": {"full_name": "o/r"}}},
                {"number": 5, "head": {"ref": "vidhi/add-rule-a", "repo": {"full_name": "o/r"}}},
                {"number": 6, "head": {"ref": "vidhi/add-rule-b", "repo": {"full_name": "x/r"}}},
            ]
            return httpx.Response(200, json=pulls)
        return httpx.Response(200, json={})

    client = RuleClient(token="t", repository="o/r", transport=httpx.MockTransport(answer))
    assert client.branch_head("main") == "abc"
    client.create_branch("vidhi/add-rule-a", "abc")
    assert ("PATCH", "/repos/o/r/git/refs/heads/vidhi/add-rule-a") in seen
    assert client.open_rule_pulls() == [(5, "vidhi/add-rule-a")]


@pytest.mark.spec082_AC11
def test_a_rule_written_over_two_lines_is_still_already_there(tmp_path: Path) -> None:
    """A rule written over two lines is still already there."""
    held = "- **B** Keep checks\n  in the service.\n- **N** Other.\n"
    github = RuleFake(contents={".harness/rules/stack/python.extra.md": held})
    assert "already there" in _run(tmp_path, github, "/add-rule python Keep checks in the service.")
