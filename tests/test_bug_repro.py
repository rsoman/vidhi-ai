"""The step that writes a bug's reproduction test, and the pipeline carrying a bug through it
(spec 002 AC26, spec 011 AC1 and AC5)."""

from pathlib import Path

import pytest

from vidhi.core.context import PrContext
from vidhi.core.project import load_project
from vidhi.core.steps import ISSUE_STEPS, STEP_ROLES
from vidhi.services.metrics import STEP_COLUMNS
from vidhi.services.pipeline import accept
from vidhi.services.run_step import ClaudeRun, run_step

from .conftest import write_settings
from .fakes import BOT
from .test_bug_triage import TRIAGE, Triage
from .test_pipeline import OWNER, Claude, Hub, ready, said, step

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def hub() -> Hub:
    hub = Hub()
    hub.add_issue(1, "bug")
    return hub


@pytest.fixture
def context(tmp_path: Path, hub: Hub) -> PrContext[Hub]:
    write_settings(tmp_path)
    project = load_project(tmp_path)
    return PrContext(project, hub, frozenset({OWNER}), frozenset({OWNER, BOT}))


@pytest.mark.AC26
def test_the_engineer_writes_the_reproduction_on_the_issue() -> None:
    assert STEP_ROLES["bug-repro"] == "engineer"
    assert "bug-repro" in ISSUE_STEPS
    assert "bug-repro" in STEP_COLUMNS
    skill = (ROOT / "skills" / "bug-repro" / "SKILL.md").read_text(encoding="utf-8")
    assert "show\n   engineer --step" in skill or "show engineer --step" in skill
    assert "Closes #" in skill
    assert "Red: bug #" in skill


@pytest.mark.AC26
def test_the_reproduction_waits_for_the_triage(hub: Hub, context: PrContext[Hub]) -> None:
    claude = Claude()
    outcome = run_step("bug-repro", 1, context, ClaudeRun(claude))
    assert outcome.code == 1
    assert claude.calls == []


@pytest.mark.spec011_AC5
def test_the_pipeline_goes_from_triage_to_the_reproduction(
    hub: Hub, context: PrContext[Hub]
) -> None:
    accept(context, ready())
    claude, sent = Triage(hub, TRIAGE), []
    step(context, claude, sent)
    assert sent == [(1, 1)]
    step(context, claude, sent, feature=1)
    assert claude.calls == ["/vidhi:bug 1", "/vidhi:bug-repro 1"]


@pytest.mark.spec011_AC6
def test_a_bug_no_criterion_covers_stops_after_triage(hub: Hub, context: PrContext[Hub]) -> None:
    class NoCriterion(Triage):
        def __call__(self, command: list[str], env: dict[str, str]) -> str:
            hub.add_labels(1, ["ai:needs-spec"])
            return super().__call__(command, env)

    accept(context, ready())
    claude, sent = NoCriterion(hub, TRIAGE), []
    step(context, claude, sent)
    assert sent == []
    assert "spec" in said(hub, 1)
    assert "ai:running" not in hub.labels(1)
    accept(context, ready())
    step(context, claude, sent)
    assert claude.calls == ["/vidhi:bug 1", "/vidhi:bug 1"]


@pytest.mark.spec011_AC9
def test_a_reproduction_that_opened_no_pr_stops_until_restarted(
    hub: Hub, context: PrContext[Hub]
) -> None:
    accept(context, ready())
    claude, sent = Triage(hub, TRIAGE), []
    step(context, claude, sent)
    step(context, claude, sent, feature=1)
    assert "no PR" in said(hub, 1)
    assert "ai:running" not in hub.labels(1)
    accept(context, ready())
    step(context, claude, sent)
    assert claude.calls[-1] == "/vidhi:bug-repro 1"
