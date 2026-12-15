"""Step definitions for features/walkthrough_check.feature (spec 002 AC23).

Ported from Vaikhari's test_walkthrough_check_feature.py. check_walkthrough is looked up when a
step runs, so a missing module fails each scenario on its own.
"""

import importlib

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.fakes import BOT, FakeGitHub

scenarios("walkthrough_check.feature")

# The project's agent App and one approver, as trusted_accounts would give them.
TRUSTED = frozenset({BOT, "the-owner", "github-actions[bot]"})


@pytest.fixture
def state() -> dict[str, object]:
    """Values the scenario's steps share: the check's exit code."""
    return {}


@given(parsers.parse('PR {pr:d} with head "{head}" labelled "{label}"'), target_fixture="github")
def pr_with_label(pr: int, head: str, label: str) -> FakeGitHub:
    """A fake PR with this head; "none" means no label at all."""
    return FakeGitHub(head_sha=head, labels=[] if label == "none" else [label])


@given("no walkthrough comment")
def no_walkthrough(github: FakeGitHub) -> None:
    """The agent App commented, but not with a walkthrough."""
    github.post_as(BOT, "Looks good.")


@given(parsers.parse('a walkthrough comment by "{author}" for head "{head}"'))
@when(parsers.parse('a walkthrough comment by "{author}" for head "{head}" is added'))
def walkthrough_by(github: FakeGitHub, author: str, head: str) -> None:
    """A walkthrough comment with its marker for this head, posted by this author."""
    github.post_as(
        author, f"Walkthrough\n<!-- harness-walkthrough v1 project=example head={head} -->"
    )


@given(parsers.parse('a walkthrough comment of project "{other}" for head "{head}"'))
def walkthrough_other(github: FakeGitHub, other: str, head: str) -> None:
    """A walkthrough marker for another project on the same PR."""
    github.post_as(BOT, f"<!-- harness-walkthrough v1 project={other} head={head} -->")


@when(parsers.parse("the walkthrough check runs on PR {pr:d}"))
def run_check(github: FakeGitHub, state: dict[str, object], pr: int) -> None:
    """Run the check as harness-walkthrough-check would, and keep its exit code."""
    check = importlib.import_module("vidhi.services.walkthrough").check_walkthrough
    state["exit"] = check(github, pr=pr, project="example", trusted=TRUSTED).code


@then("the check fails")
def check_fails(state: dict[str, object]) -> None:
    """No walkthrough for the current head."""
    assert state["exit"] == 1


@then("the check passes")
def check_passes(state: dict[str, object]) -> None:
    """A trusted walkthrough names the current head, or the PR needs none."""
    assert state["exit"] == 0


@then(parsers.parse('commit "{sha}" has status "{context}" set to "{value}"'))
def has_status(github: FakeGitHub, sha: str, context: str, value: str) -> None:
    """The latest commit status posted is on this commit, with this context and state."""
    assert github.statuses[-1][:3] == (sha, value, context)


@then(parsers.parse('the status description mentions "{text}"'))
def status_mentions(github: FakeGitHub, text: str) -> None:
    """The latest commit status's description names the text."""
    assert text in github.statuses[-1][3]
