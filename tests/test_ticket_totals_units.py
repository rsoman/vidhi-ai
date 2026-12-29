"""Smaller rules behind the totals of a ticket. No network."""

import json
from pathlib import Path

import pytest

from tests.test_run_ran_by import OWNER_ENV
from tests.totals_fake import Hub, context_for, totals_of
from vidhi.adapters.github_files import closing_numbers
from vidhi.core.project import load_project
from vidhi.core.status_comment import status_body, status_parts
from vidhi.services.interactive_step import InteractiveRun, run_interactive_step
from vidhi.services.run_step import ClaudeRun, run_step


@pytest.mark.parametrize(
    ("body", "numbers"),
    [
        ("", ()),
        ("Closes #7\r\nFixes: #9\r\n", (7, 9)),
        ("Closes #7\nCloses #7", (7,)),
        ("this does not fix #7", ()),
        ("`x` Closes #7", ()),
        ("<!-- a --> Closes #7", ()),
        ("> Closes #7", ()),
        ("## Summary\n\n* Resolves #7", (7,)),
        ("<details>\n<!--\nCloses #3\n-->\nCloses #7\n</details>", (7,)),
    ],
)
def test_closing_numbers(body: str, numbers: tuple[int, ...]) -> None:
    """Only lines that start with a closing word, outside examples, give a number."""
    assert closing_numbers(body) == numbers


@pytest.mark.parametrize("totals", ["", "2 runs"])
def test_a_status_comment_gives_back_what_was_put_in(totals: str) -> None:
    """The status text and the totals line are read out unchanged."""
    text = "**Team status**\n\nNow: Write the code\nNext: Review the code"
    assert status_parts(status_body(text, totals, "example"), "example") == (text, totals)


def test_a_review_ends_well_when_the_tickets_places_cannot_be_read(example_repo: Path) -> None:
    """A complete review still succeeds when the totals cannot be worked out."""
    hub = Hub(pulls={7: (3,)}, no_pull_list=True)

    def claude(command: list[str], env: dict[str, str]) -> str:
        """Leave a complete review and end well."""
        marker = "<!-- harness-review v1 project=example blocking=0 nonblocking=0 -->"
        hub.create_comment(7, f"Done.\n{marker}")
        return json.dumps({"type": "result", "subtype": "success", "is_error": False})

    outcome = run_step("review", 7, context_for(load_project(example_repo), hub), ClaudeRun(claude))
    assert outcome.code == 0
    assert totals_of(hub, 7) == []


def test_an_interview_does_not_start_with_a_bot_as_approver(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The wrong setting is named before Claude Code is opened."""
    monkeypatch.setenv("HARNESS_OWNER", "some[bot]")
    opened: list[list[str]] = []

    def claude(command: list[str], env: dict[str, str]) -> int:
        """Note that Claude Code was opened."""
        opened.append(command)
        return 0

    run = InteractiveRun(claude, interactive=True, folder=example_repo, environ=dict(OWNER_ENV))
    outcome = run_interactive_step("issue", "save a lesson", short=False, run=run)
    assert outcome.code == 2
    assert "may not include a bot login" in outcome.stderr
    assert opened == []
