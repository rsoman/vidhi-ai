"""The walkthrough is asked for by comment and holds nothing up."""

import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from tests.conftest import git
from tests.fakes import BOT, FakeGitHub
from tests.test_doctor_github import _good_gh, _installed, project  # noqa: F401  # pyright: ignore
from tests.test_next_step import STATES
from tests.test_pipeline import Hub
from tests.test_review_on_github import _ok
from tests.test_setup_command import good_ruleset
from vidhi.adapters.claude_cli import claude_command
from vidhi.core.constants import RUNNING_LABEL
from vidhi.core.context import PrContext
from vidhi.core.guard import decide
from vidhi.core.pipeline import next_move
from vidhi.core.pipeline_trigger import read_trigger
from vidhi.core.project import Project, load_project
from vidhi.core.team_message import WORKING, YOUR_TURN
from vidhi.services.ask_walkthrough import (
    ask_walkthrough,
    report_blocked,
    report_unfinished,
    run_walkthrough,
    take_default_branch_settings,
)
from vidhi.services.doctor import diagnose
from vidhi.services.github_settings import REQUIRED_CHECKS
from vidhi.services.pipeline_plan import plan_feature
from vidhi.services.run_step import ClaudeRun
from vidhi.services.walkthrough import check_walkthrough

ROOT = Path(__file__).resolve().parents[1]
OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})
UNFINISHED = (
    "The walkthrough did not finish. Comment `/walkthrough` to try again. You can merge without it."
)
RUNNING = "The walkthrough starts when the running step has ended."


def _hub() -> Hub:
    """A feature of the pipeline with its PR, which the team built."""
    hub = Hub()
    hub.add_issue(1, "ai:pipeline")
    hub.add_pr(2, 1)
    hub.add_labels(2, ["owner:ai"])
    return hub


def _context(loaded: Project, hub: Hub) -> PrContext[Hub]:
    """The project on this GitHub."""
    return PrContext(loaded, hub, APPROVERS, TRUSTED)


@pytest.fixture
def example(example_repo: Path) -> Project:
    """The example project."""
    return load_project(example_repo)


def _finished(state: object) -> bool:
    """Whether a state is one where only the merge is left."""
    return next_move(state).ready  # pyright: ignore[reportArgumentType]


@pytest.mark.spec054_AC1
@pytest.mark.spec054_AC2
def test_a_clean_pr_is_ready_with_no_walkthrough() -> None:
    move = next_move(STATES["ready to merge"])
    assert move.step is None
    assert move.ready
    assert (
        "Press **Merge pull request**. To have the change explained first, comment "
        "`/walkthrough`." in move.message
    )


@pytest.mark.spec054_AC3
def test_the_comment_is_one_the_workflow_reads() -> None:
    event = {
        "action": "created",
        "issue": {"number": 2, "pull_request": {}},
        "comment": {"id": 5, "body": "/walkthrough", "user": {"login": OWNER}},
    }
    trigger = read_trigger("issue_comment", event)
    assert trigger is not None
    assert trigger.kind == "walkthrough"
    assert read_trigger("issue_comment", {**event, "action": "edited"}) is None


@pytest.mark.spec054_AC3
def test_an_approvers_comment_starts_the_walkthrough_and_touches_nothing(
    example: Project,
) -> None:
    hub = _hub()
    labels = (hub.labels(1), hub.labels(2))
    asked = ask_walkthrough(_context(example, hub), 2, author=OWNER, enabled=True)
    assert asked.start
    assert hub.comments(2) == []
    assert (hub.labels(1), hub.labels(2)) == labels


@pytest.mark.spec054_AC5
def test_a_running_step_is_waited_for_with_one_reply(example: Project) -> None:
    hub = _hub()
    hub.add_labels(1, [RUNNING_LABEL])
    asked = ask_walkthrough(_context(example, hub), 2, author=OWNER, enabled=True)
    assert asked.start
    assert [c.body for c in hub.comments(2)] == [f"{WORKING}\n\n{RUNNING}"]


@pytest.mark.spec054_AC6
@pytest.mark.parametrize(
    ("case", "author", "enabled", "reason"),
    [
        ("open", "mallory", True, "approver"),
        ("open", OWNER, False, "off"),
        ("own", OWNER, True, "team"),
        ("closed", OWNER, True, "closed"),
        ("issue", OWNER, True, "pull request"),
        ("fork", OWNER, True, "team"),
    ],
)
def test_a_comment_that_cannot_start_gets_one_reply(
    example: Project, case: str, author: str, enabled: bool, reason: str
) -> None:
    hub = _hub()
    if case == "own":
        hub.remove_label(2, "owner:ai")
    if case == "closed":
        hub.prs[2] = replace(hub.prs[2], state="closed")
    if case == "fork":
        hub.prs[2] = replace(hub.prs[2], head_repo="someone/example")
    number = 1 if case == "issue" else 2
    asked = ask_walkthrough(
        _context(example, hub), number, author=author, enabled=enabled, on_pr=case != "issue"
    )
    assert not asked.start
    (reply,) = hub.comments(number)
    assert reason in reply.body


def _run(loaded: Project, hub: Hub, posts: bool) -> int:
    """Run the walkthrough step on PR 2; Claude posts the walkthrough, or nothing."""

    def claude(command: list[str], env: dict[str, str]) -> str:
        if posts:
            head = hub.pull_request(2).head_sha
            marker = f"<!-- harness-walkthrough v1 project=example head={head} -->"
            hub.create_comment(2, f"What this PR gives you.\n{marker}")
        return _ok().stdout

    context = _context(loaded, hub)
    return run_walkthrough(context, 2, ClaudeRun(claude, repo=None)).code


@pytest.mark.spec054_AC3
@pytest.mark.spec054_AC4
def test_the_walkthrough_runs_at_any_point_and_changes_no_label(example: Project) -> None:
    # The spec is not approved, which holds up every other step on a PR.
    hub = _hub()
    labels = (hub.labels(1), hub.labels(2))
    assert _run(example, hub, posts=True) == 0
    assert (hub.labels(1), hub.labels(2)) == labels
    assert not any(UNFINISHED in c.body for c in hub.comments(2))


@pytest.mark.spec054_AC7
def test_a_walkthrough_that_posts_nothing_says_so_once(example: Project) -> None:
    hub = _hub()
    labels = hub.labels(2)
    assert _run(example, hub, posts=False) == 0
    assert [c.body for c in hub.comments(2) if UNFINISHED in c.body] == [
        f"{YOUR_TURN}\n\n{UNFINISHED}"
    ]
    assert hub.labels(2) == labels


@pytest.mark.spec054_AC7
def test_a_run_github_cut_off_says_so_too(example: Project) -> None:
    hub = _hub()
    report_unfinished(_context(example, hub), 2)
    assert [c.body for c in hub.comments(2)] == [f"{YOUR_TURN}\n\n{UNFINISHED}"]


@pytest.mark.spec054_AC4
def test_a_walkthrough_run_never_changes_the_next_move(example: Project) -> None:
    # The engineer was already sent back once for a missing explanation. That rule reads the latest
    # run, so a walkthrough counted as a run would send the engineer again.
    hub = Hub(files=["tests/test_x.py"], contents={"tests/test_x.py": "def f():\n    pass\n"})
    hub.add_issue(1, "ai:pipeline")
    hub.add_pr(2, 1)
    hub.create_comment(2, "/approve-spec", OWNER)
    for step in ("plan", "tests", "triage"):
        fields = f"project=example role=x step={step} round=1 outcome=ok head=h0"
        hub.create_comment(2, f"<!-- harness-run v1 {fields} -->")
    without = plan_feature(_context(example, hub), hub.issue(1), fresh=False).move
    assert without.step is None
    fields = "project=example role=x step=walkthrough round=1 outcome=ok head=h0"
    hub.create_comment(2, f"<!-- harness-run v1 {fields} -->")
    assert plan_feature(_context(example, hub), hub.issue(1), fresh=False).move == without


@pytest.mark.spec054_AC8
def test_setup_adds_no_walkthrough_and_asks_for_no_check() -> None:
    assert "harness/walkthrough" not in REQUIRED_CHECKS
    assert not (ROOT / "project-template/.github/workflows/vidhi-walkthrough.yml").exists()


@pytest.mark.spec054_AC8
def test_a_pr_of_the_team_passes_the_old_check_without_a_walkthrough() -> None:
    github = FakeGitHub()
    outcome = check_walkthrough(github, pr=7)
    assert outcome.code == 0
    ((_, state, context, said),) = github.statuses
    assert (state, context) == ("success", "harness/walkthrough")
    assert "not needed" in said


@pytest.mark.spec054_AC9
@pytest.mark.parametrize(("file", "check"), [(True, False), (False, True), (False, False)])
def test_the_health_check_says_how_to_remove_an_old_walkthrough_check(
    project: Path,  # noqa: F811
    file: bool,
    check: bool,
) -> None:
    if file:
        path = project / ".github/workflows/vidhi-walkthrough.yml"
        shutil.copy(ROOT / ".github/workflows/walkthrough.yml", path)
    gh = _good_gh()
    if check:
        gh.rulesets = {
            **gh.rulesets,
            7: good_ruleset((*REQUIRED_CHECKS, "CI / test", "harness/walkthrough")),
        }
    outcome = diagnose(
        project,
        generic_dir=ROOT / "rules",
        running_version=load_project(project).vidhi_version,
        github=gh,
        app_slug=_installed,
    )
    notes = [line.text for line in outcome.lines if "walkthrough" in line.text]
    if not (file or check):
        assert notes == []
        return
    (note,) = notes
    assert note.startswith("Note:")
    assert "vidhi-walkthrough.yml" in note
    assert note.index("harness/walkthrough") < note.index("vidhi-walkthrough.yml")
    assert "harness/walkthrough" in note
    assert not any(line.error and "walkthrough" in line.text for line in outcome.lines)


@pytest.mark.spec054_AC3
def test_the_team_cannot_ask_for_a_walkthrough_itself(example: Project) -> None:
    call = {"command": "gh pr comment 2 --body '/walkthrough'"}
    assert not decide("engineer", "Bash", call, example).allowed


@pytest.mark.spec054_AC3
@pytest.mark.spec054_AC5
def test_the_workflow_runs_the_walkthrough_in_the_pipelines_queue() -> None:
    text = (ROOT / ".github/workflows/step.yml").read_text(encoding="utf-8")
    job = text.split("\n  walkthrough:\n")[1].split("\n  walkthrough-cleanup:\n")[0]
    assert "group: vidhi-pipeline-${{ github.repository }}" in job
    assert "harness-pipeline walkthrough " in job
    assert "startsWith(github.event.comment.body, '/walkthrough')" in text


@pytest.mark.spec054_AC3
def test_no_team_run_starts_tools_the_checkout_names() -> None:
    # A project file can name a tool server that Claude Code starts, with the run's secrets.
    assert "--strict-mcp-config" in claude_command("/vidhi:walkthrough 2", model="sonnet")


@pytest.mark.spec054_AC3
def test_the_run_takes_its_settings_from_the_default_branch(git_repo: Path) -> None:
    files = [".claude/settings.json", ".harness/project.toml", ".github/workflows/ci.yml"]
    for name in files:
        (git_repo / name).parent.mkdir(parents=True, exist_ok=True)
        (git_repo / name).write_text("default\n", encoding="utf-8")
    git(git_repo, "add", "-A", "-f")
    git(git_repo, "commit", "-qm", "Start")
    git(git_repo, "branch", "default")
    for name in files:
        (git_repo / name).write_text("from the PR\n", encoding="utf-8")
    (git_repo / ".claude/hooks.sh").write_text("run me\n", encoding="utf-8")
    git(git_repo, "add", "-A", "-f")
    git(git_repo, "commit", "-qm", "The PR")
    take_default_branch_settings(git_repo, "default")
    assert [(git_repo / name).read_text(encoding="utf-8") for name in files] == ["default\n"] * 3
    assert not (git_repo / ".claude/hooks.sh").exists()


@pytest.mark.spec054_AC6
def test_a_project_that_cannot_run_says_why_on_the_pr(example: Project) -> None:
    hub = _hub()
    report_blocked(_context(example, hub), 2, ["The settings name another version."])
    (reply,) = hub.comments(2)
    assert reply.body == (
        f"{YOUR_TURN}\n\nThe walkthrough did not start: The settings name another version."
    )


@pytest.mark.spec054_AC6
def test_with_the_pipeline_off_the_reply_says_how_to_get_one(example: Project) -> None:
    hub = _hub()
    ask_walkthrough(_context(example, hub), 2, author=OWNER, enabled=False)
    assert "`harness-step walkthrough 2`" in hub.comments(2)[0].body


@pytest.mark.spec054_AC7
def test_a_push_during_the_run_does_not_make_it_unfinished(example: Project) -> None:
    hub = _hub()

    def claude(command: list[str], env: dict[str, str]) -> str:
        head = hub.pull_request(2).head_sha
        marker = f"<!-- harness-walkthrough v1 project=example head={head} -->"
        hub.create_comment(2, f"What this PR gives you.\n{marker}")
        hub.prs[2] = replace(hub.prs[2], head_sha="pushed")
        return _ok().stdout

    assert run_walkthrough(_context(example, hub), 2, ClaudeRun(claude, repo=None)).code == 0
    assert not [c for c in hub.comments(2) if c.body == UNFINISHED]


@pytest.mark.spec054_AC7
def test_a_lost_transcript_does_not_make_it_unfinished() -> None:
    text = (ROOT / ".github/workflows/step.yml").read_text(encoding="utf-8")
    job = text.split("\n  walkthrough:\n")[1].split("\n  walkthrough-cleanup:\n")[0]
    assert "continue-on-error: true" in job.split("Keep the transcript")[1]
    assert "VIDHI_DEFAULT_BRANCH:" in job
