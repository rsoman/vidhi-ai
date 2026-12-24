"""What every issue the team writes looks like, so someone new to it can read it."""

from vidhi.core.named_parts import part_problems, read_parts

NOTES = "Technical notes"
# The lists an interview keeps. They may be left out and do not count towards the word limit.
DECISION_LISTS = ("Decisions from the interview", "Open decisions and assumptions")
# Every part, in the order an issue has them.
PARTS = (
    "In short",
    "What happens today",
    "Why it matters",
    "What should happen",
    "Done when",
    "Not included",
    *DECISION_LISTS,
    NOTES,
)
OPTIONAL = frozenset({"Not included", *DECISION_LISTS})
# The most words before the technical notes, so an issue reads on one screen.
MOST_WORDS = 300


def shape_problems(body: str) -> list[str]:
    """Everything that stops this text from being an issue a new reader can follow."""
    parts = read_parts(body, levels=(2, 3))
    # Whatever follows the technical notes belongs to them.
    end = next((i for i, part in enumerate(parts) if part.name == NOTES), len(parts))
    parts = parts[: end + 1]
    problems = part_problems(parts, order=PARTS, optional=OPTIONAL)
    words = sum(
        len(part.text.split()) for part in parts if part.name not in (NOTES, *DECISION_LISTS)
    )
    if words > MOST_WORDS:
        problems.append(f'{words} words before "{NOTES}", at most {MOST_WORDS}')
    return problems
