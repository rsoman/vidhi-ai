"""Steps for features/design_gates.feature (spec 009: the design step's gates).

Registered in test_run_records_feature.py, like rule_steps.py, because the scenarios also use that
module's PR, "commented", "no approver is named", "owner runs harness-step" and "Claude ran" steps.
"""

from pytest_bdd import given, parsers, then

from tests.fakes import FakeGitHub
from vidhi.core.github import LabelEvent


@given(parsers.parse('"{actor}" put the "{label}" label on the PR'))
def label_put_on(github: FakeGitHub, actor: str, label: str) -> None:
    """The label is on the PR and the history says who put it there."""
    if label not in github.labels:
        github.labels.append(label)
    github.events.append(LabelEvent("labeled", label, actor))


@given(parsers.parse('"{actor}" took the "{label}" label off the PR'))
def label_taken_off(github: FakeGitHub, actor: str, label: str) -> None:
    """The label is gone from the PR and the history says who took it off."""
    github.labels.remove(label)
    github.events.append(LabelEvent("unlabeled", label, actor))


@then(parsers.parse('PR {pr:d} has {count:d} reply saying "{text}"'))
@then(parsers.parse('PR {pr:d} has {count:d} replies saying "{text}"'))
def replies_saying(github: FakeGitHub, pr: int, count: int, text: str) -> None:
    """How many replies (comments answering a command) hold this text."""
    replies = [c for c in github.comments(pr) if "harness-command v1" in c.body and text in c.body]
    assert len(replies) == count
