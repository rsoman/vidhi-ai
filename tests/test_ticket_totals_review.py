"""What a failed update of the totals says, and which PR descriptions are read for a ticket.
No network: GitHub is a stand-in."""

from pathlib import Path

import pytest

from tests.totals_fake import Hub, context_for
from vidhi.adapters import github_files
from vidhi.core.outcome import Outcome
from vidhi.core.project import load_project
from vidhi.services.ticket_totals import update_totals


@pytest.mark.spec067_AC12
def test_totals_that_cannot_be_updated_are_not_an_error_line(example_repo: Path) -> None:
    """The note goes to the run's log, so it is never taken as why a run failed."""
    hub = Hub(pulls={7: (3,)})
    hub.no_pull_list = True
    outcome = Outcome()
    update_totals(context_for(load_project(example_repo), hub), 7, outcome)
    assert "The totals were not updated: " in outcome.stdout
    assert outcome.stderr == ""


@pytest.mark.spec067_AC4
def test_only_descriptions_that_name_the_issue_are_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """A PR that does not mention the issue's number is skipped without being read."""
    read: list[str] = []
    real = github_files.closing_numbers

    def noted(body: str) -> tuple[int, ...]:
        """Note the description and read it as usual."""
        read.append(body)
        return real(body)

    monkeypatch.setattr(github_files, "closing_numbers", noted)
    bodies = ["Closes #7", "Closes #70", "Closes #8", "", "Closes #007"]
    pulls = [{"number": number, "body": body} for number, body in enumerate(bodies, start=10)]
    found = github_files.closers(pulls, 7)
    assert [closer.number for closer in found] == [10, 14]
    assert read == ["Closes #7", "Closes #007"]
