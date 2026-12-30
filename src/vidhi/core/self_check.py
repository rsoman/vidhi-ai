"""What the engineer's self-check has to say, and what one leaves out."""

from collections.abc import Sequence
from dataclasses import dataclass

from vidhi.core.written_answers import missing_answers

# The heading every self-check has. After a fix it also has one heading per fixed finding, its id.
USES = "What else uses this"


@dataclass(frozen=True)
class Gaps:
    """What a self-check leaves out: the findings it does not cover, and what to tell the team."""

    uncovered: tuple[str, ...] = ()
    message: str = ""


def self_check_gaps(
    texts: Sequence[str], fixed: Sequence[str], *, work: str = "pushed code", what: str = ""
) -> Gaps:
    """What is missing in the most complete self-check among these comments. One that does not say
    what else uses the change covers no finding."""
    headings = [USES, *fixed]
    missing = missing_answers(texts, headings)
    if not missing:
        return Gaps()
    ids = [heading for heading in missing if heading != USES]
    problems: list[str] = []
    if missing == headings:
        problems = [f"The step {work} with no self-check."]
        if ids:
            problems.append(f"It has to cover {', '.join(ids)}.")
    else:
        if USES in missing:
            used = what or "the changed code"
            problems.append(f"The self-check does not say what else uses {used}.")
        if ids:
            problems.append(f"The self-check does not cover {', '.join(ids)}.")
    uncovered = fixed if USES in missing else ids
    return Gaps(tuple(uncovered), " ".join([*problems, "Run the step again."]))
