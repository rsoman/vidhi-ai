"""A step is ok only when its result is on GitHub (spec 051)."""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from tests.conftest import git, plan_opening, walkthrough_text, write_settings
from tests.fakes import BOT, FakeGitHub, leave_result
from tests.test_pipeline import OWNER, Claude, Hub, ready, said, step
from tests.test_plan_challenge import plan_finding
from vidhi.core.context import PrContext
from vidhi.core.ledger import Ledger, save_ledger
from vidhi.core.pipeline import Trigger
from vidhi.core.project import load_project
from vidhi.services import run_step as run_step_module
from vidhi.services.check_findings import check_finding
from vidhi.services.owner_commands import FindingMove, add_findings, load_ledger
from vidhi.services.pipeline import accept
from vidhi.services.run_step import ClaudeRun, run_step
from vidhi.services.tell_owner import tell_owner

ROOT = Path(__file__).resolve().parent.parent
ISSUE, PR = 1, 2
RESTART = "Comment `/run-next` to carry on."
# Each review step with the name in its comment's hidden line.
REVIEWS = {
    "spec-review": "spec-review",
    "review-tests": "test-review",
    "bug-check": "bug-check",
    "review": "review",
    "qa": "qa",
}
ON_ISSUE = ("spec", "bug-repro")
STEPS = (*ON_ISSUE, "plan", *REVIEWS, "walkthrough")
Act = Callable[[], None]


class Team(Claude):
    """A stand-in for Claude that does something, then says it is done."""

    def __init__(self, act: Act = lambda: None, text: str = "All done.") -> None:
        """Keep what to do and what to say last."""
        super().__init__(text=text)
        self.act = act

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        """Do it, then answer."""
        self.act()
        return super().__call__(command, env)


@pytest.fixture
def hub() -> Hub:
    """One issue without a PR."""
    hub = Hub()
    hub.add_issue(ISSUE)
    return hub


@pytest.fixture
def context(tmp_path: Path, hub: Hub) -> PrContext[Hub]:
    """The example project on that GitHub."""
    write_settings(tmp_path)
    return PrContext(load_project(tmp_path), hub, frozenset({OWNER}), frozenset({OWNER, BOT}))


@pytest.fixture
def no_gates(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let every step start, so each one can be tried alone."""
    monkeypatch.setattr(run_step_module, "pass_gates", lambda gate: None)


def target_of(hub: Hub, name: str) -> int:
    """The issue for the steps that work on one, else a PR that closes it."""
    if name in ON_ISSUE:
        return ISSUE
    hub.add_pr(PR, ISSUE)
    return PR


def review_text(name: str, blocking: int = 0, nonblocking: int = 0) -> str:
    """A review comment with its hidden line."""
    counts = f"blocking={blocking} nonblocking={nonblocking}"
    return f"The review.\n<!-- harness-{REVIEWS[name]} v1 project=example {counts} -->"


def finding(number: int, name: str = "review") -> dict[str, object]:
    """One small finding of a review."""
    return {
        "id": f"R{number}",
        "step": name,
        "round": 1,
        "blocking": False,
        "confidence": "high",
        "rule": f"rule {number}",
        "file": "src/app.py",
        "line_start": number,
        "line_end": number,
        "evidence": f"Problem {number}.",
        "bug": False,
        "security": False,
        "repro": None,
    }


def add(context: PrContext[Hub], *numbers: int, name: str = "review") -> None:
    """Put findings in the PR's list, as the reviewer does."""
    text = json.dumps([finding(n, name) for n in numbers])
    assert add_findings(context, pr=PR, findings_json=text, changed={}).code == 0


def good_result(hub: Hub, name: str) -> Act:
    """What the step has to leave."""
    if name in ON_ISSUE:
        return lambda: hub.add_pr(PR, ISSUE)
    if name == "plan":
        return lambda: _post(hub, PR, "The plan is in docs/plans/001-x.md.")
    if name == "walkthrough":
        line = "<!-- harness-walkthrough v1 project=example head=h1 -->"
        return lambda: _post(hub, PR, f"{walkthrough_text()}\n{line}")
    return lambda: _post(hub, PR, review_text(name))


def _post(hub: Hub, number: int, text: str) -> None:
    """Post a comment as the team."""
    hub.create_comment(number, text)


def by_hand(
    context: PrContext[Hub], name: str, number: int, team: Claude, repo: Path | None = None
) -> tuple[int, str]:
    """Run one step as the command does; return its exit code and what it printed."""
    outcome = run_step(name, number, context, ClaudeRun(team, repo=repo))
    tell_owner(context, name, number, outcome)
    return outcome.code, "\n".join(line.text for line in outcome.lines)


@pytest.mark.spec051_AC1
@pytest.mark.spec051_AC12
@pytest.mark.usefixtures("no_gates")
@pytest.mark.parametrize("name", STEPS)
def test_a_step_that_leaves_its_result_is_ok(hub: Hub, context: PrContext[Hub], name: str) -> None:
    number = target_of(hub, name)
    code, _ = by_hand(context, name, number, Team(good_result(hub, name)))
    assert code == 0
    assert "outcome=ok" in said(hub, number)
    assert "did not finish" not in said(hub, number)


@pytest.mark.spec051_AC1
@pytest.mark.usefixtures("no_gates")
@pytest.mark.parametrize("name", ON_ISSUE)
def test_a_comment_on_the_issue_is_a_result_too(
    hub: Hub, context: PrContext[Hub], name: str
) -> None:
    team = Team(lambda: _post(hub, ISSUE, "1. Which limit do you want?"))
    assert by_hand(context, name, ISSUE, team)[0] == 0


@pytest.mark.spec051_AC2
@pytest.mark.usefixtures("no_gates")
@pytest.mark.parametrize("name", STEPS)
def test_a_step_that_leaves_nothing_is_not_finished(
    hub: Hub, context: PrContext[Hub], name: str
) -> None:
    number = target_of(hub, name)
    code, printed = by_hand(context, name, number, Team())
    assert code == 1
    assert f"The {name} step did not finish" in printed
    assert "outcome=error" in said(hub, number)
    assert "outcome=ok" not in said(hub, number)


@pytest.mark.spec051_AC1
@pytest.mark.usefixtures("no_gates")
@pytest.mark.parametrize("name", [*REVIEWS, "walkthrough", "plan"])
def test_the_result_of_an_earlier_run_does_not_count(
    hub: Hub, context: PrContext[Hub], name: str
) -> None:
    number = target_of(hub, name)
    good_result(hub, name)()
    assert by_hand(context, name, number, Team())[0] == 1


@pytest.mark.spec051_AC1
@pytest.mark.usefixtures("no_gates")
def test_a_closed_pr_is_no_result(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_pr(PR, ISSUE)
    hub.prs[PR] = replace(hub.prs[PR], state="closed")
    assert by_hand(context, "spec", ISSUE, Team())[0] == 1


@pytest.mark.spec051_AC1
@pytest.mark.usefixtures("no_gates")
def test_a_walkthrough_of_another_commit_is_no_result(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_pr(PR, ISSUE)
    line = "<!-- harness-walkthrough v1 project=example head=old -->"
    team = Team(lambda: _post(hub, PR, f"# Walkthrough\n{line}"))
    assert by_hand(context, "walkthrough", PR, team)[0] == 1


@pytest.mark.spec051_AC2
@pytest.mark.usefixtures("no_gates")
def test_a_comment_with_only_a_hidden_line_is_no_result(hub: Hub, context: PrContext[Hub]) -> None:
    line = "<!-- harness-questions v1 project=example step=spec count=0 -->"
    assert by_hand(context, "spec", ISSUE, Team(lambda: _post(hub, ISSUE, line)))[0] == 1


@pytest.mark.spec051_AC2
@pytest.mark.usefixtures("no_gates")
def test_the_harnesss_own_comments_are_no_result(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_pr(PR, ISSUE)
    code, _ = by_hand(context, "plan", PR, Team(lambda: add(context, 1)))
    assert code == 1


@pytest.mark.spec051_AC2
@pytest.mark.usefixtures("no_gates")
def test_an_empty_test_review_does_not_freeze_the_tests(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_pr(PR, ISSUE)
    by_hand(context, "review-tests", PR, Team())
    assert "freeze=" not in said(hub, PR)


@pytest.mark.spec051_AC2
def test_the_pipeline_does_not_go_on_after_an_empty_step(hub: Hub, context: PrContext[Hub]) -> None:
    accept(context, ready())
    sent: list[tuple[int, int]] = []
    step(context, Team(), sent)
    assert sent == []
    assert "ai:needs-human" in hub.labels(ISSUE)


@pytest.mark.spec051_AC3
@pytest.mark.usefixtures("no_gates")
@pytest.mark.parametrize(("named", "added"), [(3, 1), (1, 0), (0, 1)])
def test_a_review_that_names_another_number_of_findings_is_not_finished(
    hub: Hub, context: PrContext[Hub], named: int, added: int
) -> None:
    hub.add_pr(PR, ISSUE)
    hub.add_labels(PR, ["owner:ai"])

    def act() -> None:
        """Post a review that names one number and add another."""
        _post(hub, PR, review_text("review", nonblocking=named))
        add(context, *range(1, added + 1))

    code, _ = by_hand(context, "review", PR, Team(act))
    assert code == 1
    word = "finding" if named == 1 else "findings"
    expected = f"The review names {named} {word}, but the findings list got {added}."
    assert expected in said(hub, PR)


@pytest.mark.spec051_AC3
@pytest.mark.usefixtures("no_gates")
def test_the_findings_of_an_unfinished_review_are_taken_back(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_pr(PR, ISSUE)
    add(context, 1)
    by_hand(context, "review", PR, Team(lambda: add(context, 2)))
    assert [f.id for f in load_ledger(hub, context.project, PR).findings] == ["R1"]


@pytest.mark.spec051_AC3
@pytest.mark.usefixtures("no_gates")
def test_a_review_may_count_an_older_finding_that_is_still_open(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_pr(PR, ISSUE)
    add(context, 1)

    def act() -> None:
        """Say the older finding is not fixed, and post the review."""
        move = FindingMove("R1", "not-fixed", "")
        assert check_finding(context, move, pr=PR, role="lead-engineer").code == 0
        _post(hub, PR, review_text("review", nonblocking=1))

    assert by_hand(context, "review", PR, Team(act))[0] == 0


@pytest.mark.spec051_AC3
@pytest.mark.usefixtures("no_gates")
def test_a_review_stopped_for_going_in_circles_keeps_its_own_message(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_pr(PR, ISSUE)

    def act() -> None:
        """The harness refuses a finding that was fixed before."""
        _post(hub, PR, review_text("review", nonblocking=1))
        _post(hub, PR, "Loop stopped: R2 repeats R1. Owner: `/fix` for one more round.")

    assert by_hand(context, "review", PR, Team(act))[0] == 0
    assert "the findings list got" not in said(hub, PR)


@pytest.mark.spec051_AC4
def test_one_comment_says_what_is_missing_and_how_to_carry_on(
    hub: Hub, context: PrContext[Hub]
) -> None:
    accept(context, ready())
    step(context, Team(text="I could not open the PR."), [])
    told = [c.body for c in hub.comments(ISSUE) if "did not finish" in c.body]
    assert told == [
        f"Your turn.\n\nWhat you do now\n\n{RESTART}\n\nWhy: The spec step stopped. "
        "The spec step did not finish: no PR closes issue 1.\n"
        "The team's last message:\nI could not open the PR."
    ]
    assert sum("/run-next" in c.body for c in hub.comments(ISSUE)) == 1


@pytest.mark.spec051_AC4
@pytest.mark.usefixtures("no_gates")
def test_the_comment_names_the_branch_with_pushed_work(
    hub: Hub, context: PrContext[Hub], git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    remote = tmp_path_factory.mktemp("remote")
    git(remote, "init", "-q", "--bare")
    git(git_repo, "remote", "add", "origin", str(remote))
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-qm", "start")
    git(git_repo, "push", "-q", "origin", "main")

    def act() -> None:
        """Push a branch and open no PR."""
        git(git_repo, "checkout", "-q", "-b", "spec-060-x")
        git(git_repo, "commit", "-q", "--allow-empty", "-m", "spec")
        git(git_repo, "push", "-q", "origin", "spec-060-x")

    by_hand(context, "spec", ISSUE, Team(act), git_repo)
    expected = "no PR closes issue 1. Its work is on the branch `spec-060-x`."
    assert expected in said(hub, ISSUE)


@pytest.mark.spec051_AC4
@pytest.mark.usefixtures("no_gates")
def test_a_branch_that_was_not_pushed_is_not_named(
    hub: Hub, context: PrContext[Hub], git_repo: Path
) -> None:
    git(git_repo, "commit", "-q", "--allow-empty", "-m", "start")
    team = Team(lambda: _checkout(git_repo))
    by_hand(context, "spec", ISSUE, team, git_repo)
    assert "Its work is on the branch" not in said(hub, ISSUE)


def _checkout(repo: Path) -> None:
    """Start a branch without pushing it."""
    git(repo, "checkout", "-q", "-b", "spec-061-y")


@pytest.mark.spec051_AC5
@pytest.mark.usefixtures("no_gates")
def test_the_last_message_is_masked_and_cut(hub: Hub, context: PrContext[Hub]) -> None:
    token = "ghp_" + "a1B2" * 9
    by_hand(context, "spec", ISSUE, Team(text=f"Used {token} " + "x" * 3000))
    assert token not in said(hub, ISSUE)
    assert "[cut: the message was longer than 2000 characters]" in said(hub, ISSUE)


@pytest.mark.spec051_AC5
@pytest.mark.usefixtures("no_gates")
def test_no_last_message_is_said_so(hub: Hub, context: PrContext[Hub]) -> None:
    by_hand(context, "spec", ISSUE, Team(text=""))
    none = "The team's last message: none (the run ended with no message from the team)."
    assert none in said(hub, ISSUE)


@pytest.mark.spec051_AC6
def test_run_next_runs_the_same_step_again(hub: Hub, context: PrContext[Hub]) -> None:
    accept(context, ready())
    team = Team()
    step(context, team, [])
    hub.create_comment(ISSUE, "/run-next", OWNER)
    accept(context, Trigger("next", ISSUE, hub.comments(ISSUE)[-1]))
    step(context, team, [])
    assert team.calls == ["/vidhi:spec 1", "/vidhi:spec 1"]


@pytest.mark.spec051_AC6
@pytest.mark.parametrize("name", ON_ISSUE)
def test_the_skill_says_to_go_on_from_the_named_branch(name: str) -> None:
    skill = " ".join((ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8").split())
    assert "`Its work is on the branch`" in skill
    assert "go on from that branch" in skill


@pytest.mark.spec051_AC7
def test_a_build_that_pushed_nothing_shows_the_last_message(
    hub: Hub, context: PrContext[Hub], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run_step_module, "pass_gates", lambda gate: None)
    hub.add_labels(ISSUE, ["bug", "ai:pipeline"])
    hub.add_pr(PR, ISSUE)
    record = "role=lead-engineer step=bug-check round=1 freeze=h1 head=h1 outcome=ok"
    hub.create_comment(PR, f"<!-- harness-run v1 project=example {record} -->")
    hub.create_comment(ISSUE, "/run-next", OWNER)
    accept(context, Trigger("next", ISSUE, hub.comments(ISSUE)[-1]))
    team = Team(text="The tests need a new library.")
    step(context, team, [])
    assert team.calls == ["/vidhi:implement 2"]
    last = hub.comments(PR)[-1].body
    assert "The implement step pushed nothing." in last
    assert "The team's last message: The tests need a new library." in last


@pytest.mark.spec051_AC7
def test_no_message_sends_the_owner_to_a_comment_that_may_not_be_there() -> None:
    texts = [path.read_text(encoding="utf-8") for path in (ROOT / "src").rglob("*.py")]
    for phrase in ("Read its comment", "read the latest comment"):
        assert not [text for text in texts if phrase in text], phrase


@pytest.mark.spec051_AC1
def test_the_bug_checks_comment_ends_with_its_hidden_line() -> None:
    skill = (ROOT / "skills" / "bug-check" / "SKILL.md").read_text(encoding="utf-8")
    assert "<!-- harness-bug-check v1 project=<id> blocking=<n> nonblocking=<m> -->" in " ".join(
        skill.split()
    )


@pytest.mark.spec051_AC6
def test_a_plan_revised_by_an_unfinished_run_counts_as_revised_in_the_next(git_repo: Path) -> None:
    """The first run revises the plan and posts nothing; the second only posts its comment."""
    plan = "docs/plans/001-x.md"
    _commit(git_repo, "specs/001-x.md", "- **AC1** It greets.\n")
    _commit(
        git_repo,
        plan,
        _plan("A"),
    )
    github = FakeGitHub(head_sha=git(git_repo, "rev-parse", "HEAD"), files=["specs/001-x.md"])
    github.post_as(OWNER, "/approve-spec")
    found = plan_finding(status="accepted")
    save_ledger(github, pr=7, ledger=Ledger((found,)), project="example")
    context = PrContext(load_project(git_repo), github, frozenset({OWNER}), frozenset({BOT}))

    def revise() -> None:
        """Change the plan and push it."""
        _commit(
            git_repo,
            plan,
            _plan("B"),
        )
        github.head_sha = git(git_repo, "rev-parse", "HEAD")

    assert run_step("plan", 7, context, ClaudeRun(Team(revise), repo=git_repo)).code == 1
    second = Team(lambda: leave_result(github, "plan"))
    outcome = run_step("plan", 7, context, ClaudeRun(second, repo=git_repo))
    assert outcome.code == 0, outcome.stderr


def _plan(promise: str) -> str:
    """A complete plan with one promise."""
    tests = f"## Changes\n\nOne change.\n\n## Tests\n\n- AC1, Promise 1: {promise.lower()}.\n"
    return f"{plan_opening()}## Promises\n\n1. {promise}.\n\n{tests}"


def _commit(repo: Path, name: str, text: str) -> None:
    """Write one file and commit everything."""
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", name)


@pytest.mark.spec051_AC7
def test_a_step_that_asks_for_the_owner_shows_its_last_message(
    hub: Hub, context: PrContext[Hub]
) -> None:
    accept(context, ready())

    def ask() -> None:
        """Ask on the issue and label it."""
        _post(hub, ISSUE, "1. Which limit do you want?")
        hub.add_labels(ISSUE, ["ai:needs-human"])

    step(context, Team(ask, text="I asked one question."), [])
    last = hub.comments(ISSUE)[-1].body
    assert last.startswith("Your turn.\n\nWhat you do now\n\nAnswer the team's questions")
    assert "I asked one question." in last
    assert "in one comment that starts with `/run-next`." in last
