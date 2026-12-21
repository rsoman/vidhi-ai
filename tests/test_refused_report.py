"""A refused architecture report stays readable, and the run record covers the whole run
(spec 032)."""

import json
from pathlib import Path

import pytest

from vidhi.adapters.claude_cli import result_message
from vidhi.core.architecture_report import Expect, check_report, parse_report
from vidhi.core.run_record import seconds_between
from vidhi.services.architecture_review import last_complete_report

from . import test_architecture_review as review
from .arch_hub import Hub
from .arch_report import FILES, GOOD, replace
from .test_architecture_review import Reviewer, context_for, report_issue, start

# The review tests' fixtures, used here by name.
hub = review.hub
repo = review.repo

ROOT = Path(__file__).resolve().parent.parent
BROKEN = GOOD.replace("| yes |", "| partly |")
LONG_VERDICT = (
    "The codebase is mostly sound and well layered. " * 10
    + "The biggest problem is that a service reads the environment."
)


def _body(hub: Hub) -> str:
    """The body of the one report issue."""
    return hub.issues[report_issue(hub)].body


@pytest.mark.spec032_AC1
def test_a_refused_report_stays_on_the_closed_issue_under_its_problems(
    repo: Path, hub: Hub
) -> None:
    code, _, _ = start(repo, hub, Reviewer(hub, repo, draft=BROKEN))
    body = _body(hub)
    assert code == 1
    assert "Mixed says 'partly'" in body
    heading = "## Refused report (not a complete report)"
    assert heading in body
    assert body.index("Mixed says 'partly'") < body.index(heading)
    assert "### A1: Environment read in a service" in body.split(heading, 1)[1]


@pytest.mark.spec032_AC2
def test_a_refused_report_is_made_safe_to_show(repo: Path, hub: Hub) -> None:
    draft = BROKEN.replace("Small functions", "Ask @someone about small functions")
    start(repo, hub, Reviewer(hub, repo, draft=draft))
    assert "@someone" not in _body(hub)
    assert "@\u200bsomeone" in _body(hub)


@pytest.mark.spec032_AC2
def test_a_refused_report_too_long_for_an_issue_is_cut_with_a_note(repo: Path, hub: Hub) -> None:
    draft = BROKEN + "\n" + ("Long notes line.\n" * 6000)
    start(repo, hub, Reviewer(hub, repo, draft=draft))
    body = _body(hub)
    assert len(body) <= 65000
    assert "cut short" in body


@pytest.mark.spec032_AC3
def test_a_refused_report_is_never_the_earlier_report(repo: Path, hub: Hub) -> None:
    start(repo, hub, Reviewer(hub, repo, draft=BROKEN))
    assert "state=unfinished" in _body(hub)
    assert last_complete_report(context_for(repo, hub)) is None


@pytest.mark.spec032_AC4
def test_the_last_message_is_not_shown_with_a_posted_report(repo: Path, hub: Hub) -> None:
    code, _, err = start(repo, hub, Reviewer(hub, repo, draft=BROKEN))
    assert code == 1
    assert "The team's last message" not in err


@pytest.mark.spec032_AC5
def test_a_long_verdict_is_a_note_not_a_refusal(repo: Path, hub: Hub) -> None:
    text = replace(
        GOOD,
        "The codebase is mostly sound. The biggest problem is that the services layer reads the "
        "environment.",
        LONG_VERDICT,
    )
    expect = Expect(total=3, files=frozenset(FILES), has_page=True, previous=())
    assert check_report(parse_report(text), expect) == []
    code, _, _ = start(repo, hub, Reviewer(hub, repo, draft=text))
    assert code == 0
    assert "The verdict is longer than one or two sentences" in _body(hub)


@pytest.mark.spec032_AC5
def test_an_empty_verdict_is_still_refused() -> None:
    text = replace(
        GOOD,
        "The codebase is mostly sound. The biggest problem is that the services layer reads the "
        "environment.",
        "",
    )
    expect = Expect(total=3, files=frozenset(FILES), has_page=True, previous=())
    assert any("Verdict" in p for p in check_report(parse_report(text), expect))


@pytest.mark.spec032_AC6
def test_the_skill_gives_the_verdict_limit() -> None:
    text = (ROOT / "skills" / "architecture-review" / "SKILL.md").read_text(encoding="utf-8")
    assert "at most 400 characters" in text


@pytest.mark.spec032_AC7
def test_turns_count_every_part_of_a_run() -> None:
    first = {"type": "result", "subtype": "success", "num_turns": 20, "duration_ms": 900_000}
    last = {"type": "result", "subtype": "success", "num_turns": 3, "duration_ms": 6_000}
    stdout = "\n".join(json.dumps(message) for message in (first, last))
    result = result_message(stdout)
    assert result is not None
    assert result["num_turns"] == 23


@pytest.mark.spec032_AC7
def test_the_run_time_is_from_start_to_end() -> None:
    assert seconds_between("2026-12-21T06:55:39Z", "2026-12-21T07:17:06Z") == 1287
