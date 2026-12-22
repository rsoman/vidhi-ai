"""Whether a spec PR changes screens. The screens label counts only when an approver added it."""

from dataclasses import dataclass

from vidhi.core.constants import SCREENS_LABEL
from vidhi.core.github import LabelEvent


@dataclass(frozen=True)
class ScreensCheck:
    """The answer for one PR, with the reason when a label was ignored or changed."""

    changes_screens: bool
    ignored: str = ""
    overridden: str = ""


def screens_check(
    labels: tuple[str, ...], events: list[LabelEvent], approvers: frozenset[str]
) -> ScreensCheck:
    """Whether the PR changes screens, using the label and who last changed it."""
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
    """What to say when someone who is not an approver changed an approver's label."""
    return (
        f"{actor or 'an unknown account'} changed the {SCREENS_LABEL} label an approver had "
        f"applied. An approver applies {SCREENS_LABEL} again to keep the design gate, or applies "
        "and then removes it if no design is wanted."
    )
