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
    carries the label and it was not counted. overridden is empty unless someone who is not an
    approver changed a label an approver had applied; then steps must refuse instead of treating
    the spec as one without screens. Both say why, in words a refusal can quote.
    """

    changes_screens: bool
    ignored: str = ""
    overridden: str = ""


def screens_check(
    labels: tuple[str, ...], events: list[LabelEvent], approvers: frozenset[str]
) -> ScreensCheck:
    """Whether the PR changes screens, from its labels now and its label history.

    Why the history: a label can be removed and put back, and the person who did it last is the one
    who answers for it now. Only an approver may switch an approver's label off, or the design gate
    could be skipped by anyone who can label.

    How:
    1. take the history of the `screens` label only (events come oldest first);
    2. if the last thing an approver did was apply it, and someone else changed it since, the
       approver's decision was overridden;
    3. otherwise, with no label on the PR now, it changes no screens and nothing is ignored;
    4. with the label on the PR, the last "labeled" event decides: an approver's counts; anyone
       else's is ignored and named, and so is a label with no record of who applied it.
    """
    history = [e for e in events if e.label == SCREENS_LABEL]
    decided = [e for e in history if e.actor in approvers]
    if decided and decided[-1].action == "labeled" and history[-1].actor not in approvers:
        return ScreensCheck(False, overridden=_overridden(history[-1].actor))
    if SCREENS_LABEL not in labels:
        return ScreensCheck(False)
    applied = [e for e in history if e.action == "labeled"]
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


def _overridden(actor: str) -> str:
    """The refusal's words when someone who is not an approver changed an approver's label.

    Why it names both ways out: when the label was taken off, an approver cannot "remove" it
    without applying it first.
    """
    return (
        f"{actor or 'an unknown account'} changed the {SCREENS_LABEL} label an approver had "
        f"applied. An approver applies {SCREENS_LABEL} again to keep the design gate, or applies "
        "and then removes it if no design is wanted."
    )
