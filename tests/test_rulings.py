"""Unit checks for spec 006 (/uphold and /dismiss by comment) that the scenarios in
features/rule_command.feature do not reach: reading the command, the GitHub calls behind the
ready check and the disputed label, the guard that keeps every role on the ready check, and the
disputed label following `harness-ledger move` too.
"""

import json
from pathlib import Path

import httpx
import pytest

from tests.fakes import FakeGitHub
from vidhi.adapters.github_rest import GitHubClient
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.guard import decide
from vidhi.core.ledger import Finding, Ledger, LedgerError, parse_ruling, save_ledger
from vidhi.core.project import load_project
from vidhi.services.owner_commands import FindingMove, load_ledger, mark_ready, move_finding


def _finding(finding_id: str, status: str, history: tuple[str, ...] = ()) -> Finding:
    """A blocking review finding with this id, status and history."""
    return Finding(
        id=finding_id,
        step="review",
        round=1,
        blocking=True,
        confidence="high",
        rule="AC1",
        file=None,
        line_start=None,
        line_end=None,
        evidence="e",
        status=status,  # type: ignore[arg-type]
        history=history,
    )


@pytest.mark.parametrize(
    ("body", "status", "ids", "reason"),
    [
        ("/uphold R3", "upheld", ("R3",), ""),
        ("  /dismiss T2", "dismissed", ("T2",), ""),
        ("/uphold R3 R5", "upheld", ("R3", "R5"), ""),
        ("/uphold R3,R5, Q1 same root cause", "upheld", ("R3", "R5", "Q1"), "same root cause"),
        ("/dismiss R3: not needed", "dismissed", ("R3",), "not needed"),
        ("/dismiss R3 - not needed\nsee the ADR", "dismissed", ("R3",), "not needed\nsee the ADR"),
        ("/uphold R3 R3", "upheld", ("R3",), ""),
        ("/uphold", "upheld", (), ""),
        ("/uphold r3", "upheld", (), "r3"),
    ],
)
def test_a_ruling_is_read_from_the_first_words(
    body: str, status: str, ids: tuple[str, ...], reason: str
) -> None:
    ruling = parse_ruling(body)
    assert ruling is not None
    assert (ruling.status, ruling.ids, ruling.reason) == (status, ids, reason)


@pytest.mark.parametrize(
    "body", ["I will /uphold R3 tomorrow", "/upholding R3", "block R3", "uphold R3", ""]
)
def test_only_a_comment_that_starts_with_the_command_is_a_ruling(body: str) -> None:
    assert parse_ruling(body) is None


def test_the_ledger_rules_only_on_a_disputed_finding() -> None:
    ledger = Ledger((_finding("R1", "accepted", ("open",)), _finding("R2", "disputed", ("open",))))
    ruled = ledger.rule("R2", "dismissed", by="the-owner", reason="")
    assert ruled.get("R2").status == "dismissed"
    assert ruled.get("R2").history == ("open", "disputed")
    assert ruled.disputed_ids() == []
    assert ledger.disputed_ids() == ["R2"]
    with pytest.raises(LedgerError, match="It is accepted, not disputed"):
        ledger.rule("R1", "upheld", by="the-owner", reason="")


def test_the_ledger_refuses_a_ruling_that_is_not_upheld_or_dismissed() -> None:
    ledger = Ledger((_finding("R2", "disputed", ("open",)),))
    with pytest.raises(LedgerError, match="upheld or dismissed"):
        ledger.rule("R2", "resolved", by="the-owner", reason="")


def _client(handler: httpx.MockTransport) -> GitHubClient:
    return GitHubClient(token="t", repository="acme/example", transport=handler)


def test_a_label_is_removed_and_a_missing_one_is_fine() -> None:
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        status = 200 if len(seen) == 1 else 404
        return httpx.Response(status, json=[] if status == 200 else {"message": "Label not found"})

    client = _client(httpx.MockTransport(handler))
    client.remove_label(7, "ai:disputed")
    client.remove_label(7, "ai:disputed")
    assert seen[0] == ("DELETE", "/repos/acme/example/issues/7/labels/ai:disputed")


def test_mark_ready_uses_the_graphql_mutation_with_the_prs_node_id() -> None:
    bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"node_id": "PR_kw1", "draft": True})
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"data": {"markPullRequestReadyForReview": {}}})

    _client(httpx.MockTransport(handler)).mark_ready(7)
    (body,) = bodies
    assert "markPullRequestReadyForReview" in str(body["query"])
    assert body["variables"] == {"id": "PR_kw1"}


def test_a_graphql_error_becomes_a_github_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"node_id": "PR_kw1"})
        return httpx.Response(200, json={"errors": [{"message": "Resource not accessible"}]})

    with pytest.raises(GitHubError, match="Resource not accessible"):
        _client(httpx.MockTransport(handler)).mark_ready(7)


def test_the_pull_request_says_whether_it_is_a_draft() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"head": {"sha": "h"}, "base": {"sha": "b"}, "labels": [], "draft": True},
        )

    assert _client(httpx.MockTransport(handler)).pull_request(7).draft


@pytest.mark.parametrize(
    "command",
    [
        "gh pr ready 7",
        "gh -R acme/example pr ready",
        "gh pr edit 7 --add-label ai:ready-to-merge",
        "gh pr edit 7 --add-label 'ai:ready-to-merge'",
        "gh api repos/acme/example/issues/7/labels -f labels[]=ai:ready-to-merge",
        "gh api graphql -f query='mutation { markPullRequestReadyForReview(input: {}) { x } }'",
    ],
)
def test_no_role_marks_a_pr_ready_past_the_dispute_check(example_repo: Path, command: str) -> None:
    project = load_project(example_repo)
    for role in project.role_writes:
        decision = decide(role, "Bash", {"command": command}, project)
        assert not decision.allowed, f"{role}: {command}"
        assert "harness-ledger ready" in decision.reason, decision.reason


@pytest.mark.parametrize(
    "command",
    [
        "uv run harness-ledger ready 7",
        "gh pr ready 7 --undo",
        "gh pr edit 7 --remove-label ai:ready-to-merge",
        "gh pr view 7 --json isDraft",
        "gh pr edit 7 --add-label ai:disputed",
    ],
)
def test_the_ready_check_leaves_other_commands_alone(example_repo: Path, command: str) -> None:
    decision = decide("engineer", "Bash", {"command": command}, load_project(example_repo))
    assert decision.allowed, decision.reason


def test_a_move_to_disputed_labels_the_pr_and_the_last_ruling_unlabels_it(
    example_repo: Path,
) -> None:
    """harness-ledger move keeps the label in step with the ledger, like the comment rulings."""
    project = load_project(example_repo)
    github = FakeGitHub(viewer="the-owner")
    save_ledger(github, pr=7, ledger=Ledger((_finding("R1", "open"),)), project="example")
    assert (
        move_finding(
            PrContext(project, github, frozenset(), frozenset()),
            FindingMove("R1", "disputed", "no"),
            pr=7,
        ).code
        == 0
    )
    assert "ai:disputed" in github.labels
    code = move_finding(
        PrContext(project, github, frozenset({"the-owner"}), frozenset()),
        FindingMove("R1", "dismissed", ""),
        pr=7,
    ).code
    assert code == 0
    assert load_ledger(github, project, 7).get("R1").status == "dismissed"
    assert "ai:disputed" not in github.labels


class _RefusingLabels(FakeGitHub):
    """A fake GitHub that refuses every label change and marking ready."""

    def add_labels(self, pr: int, labels: list[str]) -> None:
        raise GitHubError("GitHub answered 403 for /repos/acme/example/issues/7/labels")

    def convert_to_draft(self, pr: int) -> None:
        """Turn the ready PR back into a draft."""

    def mark_ready(self, pr: int) -> None:
        raise GitHubError("GitHub refused to mark PR 7 ready: Resource not accessible")


def test_a_refused_label_change_never_undoes_a_saved_ruling(example_repo: Path) -> None:
    """spec 006 AC12: the label is retried at the next run; the move itself still counts."""
    project = load_project(example_repo)
    github = _RefusingLabels(viewer="the-owner")
    save_ledger(github, pr=7, ledger=Ledger((_finding("R1", "open"),)), project="example")
    outcome = move_finding(
        PrContext(project, github, frozenset(), frozenset()),
        FindingMove("R1", "disputed", ""),
        pr=7,
    )
    assert outcome.code == 0
    assert load_ledger(github, project, 7).get("R1").status == "disputed"
    assert "ai:disputed label was not updated" in outcome.stderr


def test_a_ready_refused_by_github_fails_and_says_why(example_repo: Path) -> None:
    project = load_project(example_repo)
    github = _RefusingLabels(draft=True)
    save_ledger(
        github,
        pr=7,
        ledger=Ledger((_finding("R1", "resolved", ("open", "accepted")),)),
        project="example",
    )
    outcome = mark_ready(github, project, pr=7, label=False)
    assert outcome.code == 1
    assert "Not marked ready: GitHub refused" in outcome.stderr
