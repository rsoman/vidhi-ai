"""A step in which the guard did not start is not finished (spec 052)."""

import io
import json
from pathlib import Path

import pytest

from tests.conftest import write_settings
from tests.fakes import BOT
from tests.test_interactive_step import FakeClaude
from tests.test_interactive_step import _run as run_interview
from tests.test_pipeline import OWNER, Hub, ready, said, step
from tests.test_step_result import RESTART, Team
from vidhi.cli.hook import leave_sign, run_event
from vidhi.core.constants import GUARD_SIGN_VARIABLE
from vidhi.core.context import PrContext
from vidhi.core.project import load_project
from vidhi.services import guard_sign
from vidhi.services.pipeline import accept
from vidhi.services.run_step import ClaudeRun, run_step

ISSUE = 1
STARTS = "The harness's guard did not start"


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


class Guarded(Team):
    """A stand-in for Claude in whose run the guard is called."""

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        """Leave the sign as the hook does, then act."""
        leave_sign(env)
        return super().__call__(command, env)


@pytest.mark.spec052_AC9
@pytest.mark.usefixtures("guard_really_checked")
def test_a_run_without_the_guard_is_not_finished(hub: Hub, context: PrContext[Hub]) -> None:
    outcome = run_step("spec", ISSUE, context, ClaudeRun(Team()))
    assert outcome.code == 1
    first = next(line.text for line in outcome.lines if line.error)
    assert first.startswith(STARTS)
    assert "outcome=error" in said(hub, ISSUE)
    assert "outcome=ok" not in said(hub, ISSUE)
    assert "no PR closes issue" not in said(hub, ISSUE)


@pytest.mark.spec052_AC9
@pytest.mark.usefixtures("guard_really_checked")
def test_the_pipeline_tells_the_owner_and_stops(hub: Hub, context: PrContext[Hub]) -> None:
    accept(context, ready())
    sent: list[tuple[int, int]] = []
    step(context, Team(), sent)
    last = hub.comments(ISSUE)[-1].body
    assert sent == []
    assert STARTS in last
    assert last.endswith(RESTART)


@pytest.mark.spec052_AC9
@pytest.mark.usefixtures("guard_really_checked")
def test_a_run_with_the_guard_says_nothing_about_it(hub: Hub, context: PrContext[Hub]) -> None:
    team = Guarded(lambda: hub.add_pr(2, ISSUE))
    outcome = run_step("spec", ISSUE, context, ClaudeRun(team))
    assert outcome.code == 0, outcome.stderr
    assert STARTS not in outcome.stderr + said(hub, ISSUE)


@pytest.mark.spec052_AC9
@pytest.mark.usefixtures("guard_really_checked")
def test_an_interview_without_the_guard_is_not_finished(example_repo: Path) -> None:
    code, printed = run_interview(example_repo, FakeClaude())
    assert code == 1
    assert STARTS in printed


@pytest.mark.spec052_AC9
@pytest.mark.parametrize(
    ("event", "signs"),
    [
        ({"hook_event_name": "UserPromptExpansion", "command_name": "vidhi:spec"}, 1),
        ({"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {}}, 1),
        # Another program answers this one, before the guard is installed.
        ({"hook_event_name": "SessionStart"}, 0),
    ],
)
def test_the_guard_leaves_its_sign_when_it_is_called(
    example_repo: Path, event: dict[str, object], signs: int
) -> None:
    left: list[str] = []
    run_event(
        io.StringIO(json.dumps(event)),
        io.StringIO(),
        io.StringIO(),
        role="qa",
        project_dir=example_repo,
        rules_dir=None,
        sign=lambda: left.append("called"),
    )
    assert len(left) == signs


@pytest.mark.spec052_AC9
@pytest.mark.usefixtures("guard_really_checked")
def test_the_sign_is_found_where_the_run_looks_for_it(tmp_path: Path) -> None:
    env = {GUARD_SIGN_VARIABLE: str(tmp_path / "sign")}
    assert not guard_sign.was_called(env)
    leave_sign(env)
    assert guard_sign.was_called(env)
    # Outside a team run there is no place, and that is no error.
    leave_sign({})
