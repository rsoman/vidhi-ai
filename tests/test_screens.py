"""Whether a spec PR changes screens: only a `screens` label an approver applied counts."""

import pytest

from vidhi.core.github import LabelEvent
from vidhi.core.screens import screens_check

APPROVERS = frozenset({"the-owner"})
LABEL = ("screens",)


def _labeled(actor: str) -> LabelEvent:
    return LabelEvent("labeled", "screens", actor)


def _unlabeled(actor: str) -> LabelEvent:
    return LabelEvent("unlabeled", "screens", actor)


@pytest.mark.spec009_AC1
def test_a_label_an_approver_applied_means_the_spec_changes_screens() -> None:
    check = screens_check(LABEL, [_labeled("the-owner")], APPROVERS)
    assert check.changes_screens
    assert check.ignored == ""


@pytest.mark.spec009_AC1
def test_without_the_label_the_spec_changes_no_screens() -> None:
    check = screens_check((), [], APPROVERS)
    assert not check.changes_screens
    assert check.ignored == ""


@pytest.mark.spec009_AC1
def test_a_label_the_agent_app_applied_is_ignored_and_names_who_applied_it() -> None:
    check = screens_check(LABEL, [_labeled("acme-team[bot]")], APPROVERS)
    assert not check.changes_screens
    assert "acme-team[bot]" in check.ignored


@pytest.mark.spec009_AC1
def test_the_last_person_to_apply_the_label_decides() -> None:
    events = [_labeled("the-owner"), _unlabeled("the-owner"), _labeled("acme-team[bot]")]
    check = screens_check(LABEL, events, APPROVERS)
    assert not check.changes_screens
    assert "acme-team[bot]" in check.ignored


@pytest.mark.spec009_AC1
def test_an_approver_can_apply_the_label_again_after_someone_else() -> None:
    events = [_labeled("acme-team[bot]"), _unlabeled("the-owner"), _labeled("the-owner")]
    assert screens_check(LABEL, events, APPROVERS).changes_screens


@pytest.mark.spec009_AC1
def test_a_label_with_no_record_of_who_applied_it_does_not_count() -> None:
    check = screens_check(LABEL, [], APPROVERS)
    assert not check.changes_screens
    assert "no record" in check.ignored


@pytest.mark.spec009_AC1
def test_other_labels_do_not_count_and_do_not_confuse_the_rule() -> None:
    other = LabelEvent("labeled", "owner:ai", "acme-team[bot]")
    check = screens_check(("owner:ai", "screens"), [_labeled("the-owner"), other], APPROVERS)
    assert check.changes_screens


@pytest.mark.spec009_AC2
def test_the_answer_follows_the_label_as_it_is_now() -> None:
    """Removed after approval: the next read says no screens; put back by an approver: yes."""
    events = [_labeled("the-owner"), _unlabeled("the-owner")]
    assert not screens_check((), events, APPROVERS).changes_screens
    events.append(_labeled("the-owner"))
    assert screens_check(LABEL, events, APPROVERS).changes_screens


BOT = "acme-team[bot]"


@pytest.mark.spec009_AC1
@pytest.mark.parametrize(
    ("labels", "events"),
    [
        ((), [_labeled("the-owner"), _unlabeled(BOT)]),
        (LABEL, [_labeled("the-owner"), _unlabeled(BOT), _labeled(BOT)]),
    ],
    ids=["removed", "removed and applied again"],
)
def test_someone_else_changing_an_approvers_label_is_reported(
    labels: tuple[str, ...], events: list[LabelEvent]
) -> None:
    check = screens_check(labels, events, APPROVERS)
    assert not check.changes_screens
    assert BOT in check.overridden


@pytest.mark.spec009_AC1
@pytest.mark.parametrize(
    ("labels", "events", "screens"),
    [
        (LABEL, [_labeled("the-owner"), _unlabeled(BOT), _labeled("the-owner")], True),
        (
            (),
            [
                _labeled("the-owner"),
                _unlabeled(BOT),
                _labeled("the-owner"),
                _unlabeled("the-owner"),
            ],
            False,
        ),
    ],
    ids=["applied again", "applied then removed"],
)
def test_an_approver_settles_it_again(
    labels: tuple[str, ...], events: list[LabelEvent], screens: bool
) -> None:
    check = screens_check(labels, events, APPROVERS)
    assert check.changes_screens is screens
    assert check.overridden == ""


@pytest.mark.spec009_AC1
def test_after_an_approver_removed_it_others_changes_override_nothing() -> None:
    events = [_labeled("the-owner"), _unlabeled("the-owner"), _labeled(BOT), _unlabeled(BOT)]
    check = screens_check((), events, APPROVERS)
    assert check.overridden == ""
    assert not check.changes_screens
