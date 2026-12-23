"""The labels the harness uses, each with what it means. Setup creates them and the health check
asks for them."""

from collections.abc import Iterable

# GitHub accepts at most 100 characters per description.
LABELS: dict[str, str] = {
    "ready": "An approver starts the pipeline on this issue",
    "interview": "An approver asks the product owner to write an issue from this rough line",
    "onboarding": "An approver asks for a description of the existing code of one area",
    "screens": "An approver says that this spec changes screens, so it needs a design",
    "re-review": "Someone asks for a new review; the harness takes the label off again",
    "feature": "The issue asks for something new",
    "bug": "The issue reports something that does not work",
    "follow-up": "The issue holds work that was left over from a pull request",
    "owner:ai": "The team wrote this pull request",
    "owner:human": "A person wrote this pull request; the metrics count it apart",
    "ai:spec-review": "The spec in this pull request waits for the owner's approval",
    "ai:needs-human": "The harness stopped and waits for the owner",
    "ai:needs-spec": "No criterion covers this bug, so a spec has to say first what is right",
    "ai:stuck": "The harness tried the same thing too often and waits for the owner",
    "ai:disputed": "A finding is disputed and waits for an approver's ruling",
    "ai:ready-to-merge": "All steps are done; the owner can review and merge",
    "ai:pipeline": "The pipeline started this work",
    "ai:queued": "The pipeline starts this issue when the one before it is done",
    "ai:running": "The pipeline is running a step for this issue",
    "ai:pipeline-halted": "Claude refused all work, so the pipeline waits",
    "ai:architecture-review": "The report of an architecture review",
}


def missing_labels(present: Iterable[str]) -> list[str]:
    """The harness's labels that are not there. GitHub takes `Ready` and `ready` as the same."""
    there = {name.casefold() for name in present}
    return [name for name in LABELS if name.casefold() not in there]
