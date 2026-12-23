"""Triage says the simplest fix and how it can fail, and asks before an accepted risk is fixed
(spec 046)."""

from pathlib import Path

import pytest

from tests.conftest import write_settings
from tests.fakes import BOT
from tests.test_pipeline import OWNER, Claude, Hub, ready, said, step
from vidhi.core.bug_triage import risk_waiting
from vidhi.core.context import PrContext
from vidhi.core.github import Comment
from vidhi.core.pipeline import Trigger
from vidhi.core.project import load_project
from vidhi.services.pipeline import accept
from vidhi.services.run_step import ClaudeRun, run_step

ROOT = Path(__file__).resolve().parent.parent
TRIAGE = """The bug breaks spec 020 AC3.

### Simplest fix

Refuse the whole command.

### How it can fail

A script that needs it would stop working.
"""
QUESTION = (
    "> The risk that quoting defeats this is accepted.\n"
    "<!-- harness-accepted-risk v1 project=example -->"
)


class Triage(Claude):
    """A lead engineer that posts this triage comment on issue 1."""

    def __init__(self, hub: Hub, text: str) -> None:
        """Keep where to post and what."""
        super().__init__()
        self.hub, self.comment = hub, text

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        """Post the comment when this is the triage, then finish."""
        output = super().__call__(command, env)
        if self.calls[-1].startswith("/vidhi:bug "):
            self.hub.create_comment(1, self.comment)
        return output


@pytest.fixture
def hub() -> Hub:
    """One bug issue."""
    hub = Hub()
    hub.add_issue(1, "bug")
    return hub


@pytest.fixture
def context(tmp_path: Path, hub: Hub) -> PrContext[Hub]:
    """The example project on that GitHub."""
    write_settings(tmp_path)
    return PrContext(load_project(tmp_path), hub, frozenset({OWNER}), frozenset({OWNER, BOT}))


@pytest.mark.spec046_AC11
def test_a_triage_with_both_answers_goes_on_to_the_test(hub: Hub, context: PrContext[Hub]) -> None:
    accept(context, ready())
    claude, sent = Triage(hub, TRIAGE), []
    step(context, claude, sent)
    step(context, claude, sent, feature=1)
    assert claude.calls == ["/vidhi:bug 1", "/vidhi:bug-repro 1"]


@pytest.mark.spec046_AC11
@pytest.mark.parametrize(
    ("text", "message"),
    [
        (TRIAGE.split("### How")[0], "The triage does not say how the fix can fail."),
        (
            TRIAGE.replace("Refuse the whole command.", ""),
            "The triage does not say the simplest fix for the whole kind of problem.",
        ),
    ],
)
def test_a_triage_without_both_answers_is_not_finished(
    hub: Hub, context: PrContext[Hub], text: str, message: str
) -> None:
    accept(context, ready())
    claude, sent = Triage(hub, text), []
    step(context, claude, sent)
    assert sent == []
    assert message in said(hub, 1)
    assert "outcome=error" in said(hub, 1)
    hub.create_comment(1, "/run-next", OWNER)
    accept(context, Trigger("next", 1, hub.comments(1)[-1]))
    step(context, claude, sent)
    assert claude.calls == ["/vidhi:bug 1", "/vidhi:bug 1"]


@pytest.mark.spec046_AC11
def test_the_owner_sees_what_is_missing_when_running_by_hand(
    hub: Hub, context: PrContext[Hub]
) -> None:
    outcome = run_step("bug", 1, context, ClaudeRun(Claude()))
    assert outcome.code == 1
    assert any("how the fix can fail" in line.text for line in outcome.lines)


@pytest.mark.spec046_AC12
def test_an_accepted_risk_waits_for_the_owner(hub: Hub, context: PrContext[Hub]) -> None:
    accept(context, ready())
    claude, sent = Triage(hub, TRIAGE + QUESTION), []
    step(context, claude, sent)
    assert sent == []
    asked = hub.comments(1)[-1].body
    assert "/run-next" in asked
    assert "close the issue" in asked
    by_hand = run_step("bug-repro", 1, context, ClaudeRun(claude))
    assert by_hand.code == 1
    assert claude.calls == ["/vidhi:bug 1"]

    hub.create_comment(1, "/run-next\nYes, fix it.", OWNER)
    accept(context, Trigger("next", 1, hub.comments(1)[-1]))
    step(context, claude, sent)
    assert claude.calls == ["/vidhi:bug 1", "/vidhi:bug-repro 1"]


@pytest.mark.spec046_AC12
@pytest.mark.parametrize(
    ("comments", "waiting"),
    [
        ([], False),
        ([(BOT, TRIAGE)], False),
        ([(BOT, QUESTION)], True),
        ([("someone", QUESTION)], False),
        ([(OWNER, "/run-next"), (BOT, QUESTION)], True),
        ([(BOT, QUESTION), ("someone", "/run-next")], True),
        ([(BOT, QUESTION), (OWNER, "yes, fix it")], True),
        ([(BOT, QUESTION), (OWNER, "/run-next")], False),
        ([(BOT, QUESTION), (OWNER, "/run-next"), (BOT, QUESTION)], True),
    ],
)
def test_only_an_approvers_later_answer_counts(
    comments: list[tuple[str, str]], waiting: bool
) -> None:
    said_so = [
        Comment(number, body, author) for number, (author, body) in enumerate(comments, start=1)
    ]
    found = risk_waiting(
        said_so, project="example", trusted=frozenset({BOT}), approvers=frozenset({OWNER})
    )
    assert found is waiting


def _words(name: str) -> str:
    """A skill's text on one line, lower case."""
    text = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
    return " ".join(text.split()).lower()


@pytest.mark.spec046_AC11
@pytest.mark.spec046_AC12
@pytest.mark.parametrize(
    "rule",
    [
        "### simplest fix",
        "### how it can fail",
        "whole kind of problem",
        "accepted this behaviour as a risk",
        "quote",
        "harness-accepted-risk v1",
    ],
)
def test_the_bug_skill_holds_its_rules(rule: str) -> None:
    assert rule in _words("bug")


@pytest.mark.spec046_AC12
def test_the_reproduction_reads_the_owners_answer() -> None:
    assert "/run-next" in _words("bug-repro")
