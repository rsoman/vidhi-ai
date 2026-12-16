"""Whether a spec PR changes screens: the `screens` label, counted only when an approver applied it.

Why who applied it matters: anyone who can label a PR, the agent App included, could otherwise add
or remove the label and so send a spec through design, or past it. GitHub records who made each
label change, so the rule reads that record instead of trusting the label alone.
"""

from dataclasses import dataclass

from vidhi.core.constants import SCREENS_LABEL
from vidhi.core.github import LabelEvent


@dataclass(frozen=True)
class ScreensCheck:
    """The answer for one PR.

    changes_screens is True only for a label an approver applied. ignored is empty unless the PR
    carries the label and it was not counted; then it says why, in words a refusal can quote.
    """

    changes_screens: bool
    ignored: str = ""


def screens_check(
    labels: tuple[str, ...], events: list[LabelEvent], approvers: frozenset[str]
) -> ScreensCheck:
    """Whether the PR changes screens, from its labels now and its label history.

    Why the latest "labeled" event: a label can be removed and put back, and the person who put it
    back is the one who answers for it now.

    How:
    1. no `screens` label on the PR now: it changes no screens, nothing ignored;
    2. take the last "labeled" event for `screens` (events come oldest first). With none, we cannot
       tell who applied it, so it does not count and the message says there is no record;
    3. if that person is an approver it counts; otherwise it is ignored and the message names them.
    """
    if SCREENS_LABEL not in labels:
        return ScreensCheck(False)
    applied = [e for e in events if e.label == SCREENS_LABEL and e.action == "labeled"]
    if not applied:
        return ScreensCheck(
            False, f"ignored the {SCREENS_LABEL} label: there is no record of who applied it"
        )
    actor = applied[-1].actor
    if actor in approvers:
        return ScreensCheck(True)
    return ScreensCheck(
        False, f"ignored the {SCREENS_LABEL} label applied by {actor or 'an unknown account'}"
    )
