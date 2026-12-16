"""Steps for features/design_gates.feature (spec 009: the design step's gates).

Registered in test_run_records_feature.py, like rule_steps.py, because the scenarios also use that
module's PR, "commented", "no approver is named", "owner runs harness-step" and "Claude ran" steps.
"""

from pytest_bdd import given, parsers, then, when

from tests.fakes import BOT, FakeGitHub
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


SCREENS_COMMENT = "Screens for AC1.\n<!-- harness-design v1 project=example -->"


@given("the designer posted the screens")
@when("the designer posted the screens")
def designer_posted_screens(github: FakeGitHub) -> None:
    """The designer's own comment with the screens, marked as the design."""
    github.post_as(BOT, SCREENS_COMMENT)


@when(parsers.parse('PR {pr:d} already has a run record for step "{step}"'))
def record_posted(github: FakeGitHub, pr: int, step: str) -> None:
    """A run record posted as the harness does, also between two runs of a scenario."""
    github.post_as(
        BOT, f"<!-- harness-run v1 project=example role=designer step={step} round=1 outcome=ok -->"
    )


@when(parsers.parse('"{author}" commented "{body}"'))
def commented_later(github: FakeGitHub, author: str, body: str) -> None:
    github.post_as(author, body)


def _pins(github: FakeGitHub) -> list[str]:
    return [c.body for c in github.comments(7) if "harness-design-pin v1" in c.body]


def _ids(github: FakeGitHub, text: str) -> list[int]:
    """The ids of the comments whose body holds this text, oldest first."""
    return [c.id for c in github.comments(7) if text in c.body]


@then(parsers.parse("PR {pr:d} has {count:d} design pin"))
@then(parsers.parse("PR {pr:d} has {count:d} design pins"))
def pin_count(github: FakeGitHub, pr: int, count: int) -> None:
    assert len(_pins(github)) == count


@then("the newest pin links the screens comment and the approval")
def pin_links_screens(github: FakeGitHub) -> None:
    screens = _ids(github, "Screens for AC1")[-1]
    approval = _ids(github, "/approve-design")
    approval = [i for i in approval if "harness-design-pin" not in github.comments(7)[i - 1].body]
    pin = _pins(github)[-1]
    assert f"/pull/7#issuecomment-{screens}" in pin
    assert f"/pull/7#issuecomment-{approval[-1]}" in pin


@then("the newest pin links the design run record")
def pin_links_record(github: FakeGitHub) -> None:
    record = _ids(github, "step=design")[-1]
    assert f"/pull/7#issuecomment-{record}" in _pins(github)[-1]
