"""The words of the engineer's own check of the new tests, and how that check ends."""

from dataclasses import dataclass

CLEAN = (
    "Checked {commit}. Every criterion that needs a scenario has one tagged, and every new test "
    "fails as expected. The test review judges whether each test is a good one."
)
NOT_COMMITTED = "Commit or remove these first, then check again:"
LEAVE_THE_TEST = "Do not change a test for this."
SEE_THE_TEST = "See whether this test causes it."


@dataclass(frozen=True)
class NotJudged:
    """Why something could not be judged, and whether one test file's own limit caused it."""

    line: str
    one_file: bool = False


def not_committed(files: list[str]) -> str:
    """The files to commit or remove before the check can run."""
    return "\n".join([NOT_COMMITTED, *(f"- {name}" for name in files)])


def report(
    commit: str, not_judged: tuple[NotJudged, ...], problems: tuple[str, ...], coverage: str
) -> tuple[str, int]:
    """What the check says and its exit code: 0 clean, 1 things to fix, 2 something not judged.
    coverage is the coverage failure, or "" when every criterion has its scenario."""
    if not (not_judged or problems or coverage):
        return CLEAN.format(commit=commit), 0
    parts = [f"Checked {commit}."]
    if not_judged:
        advice = [SEE_THE_TEST if item.one_file else LEAVE_THE_TEST for item in not_judged]
        pairs = zip(not_judged, advice, strict=True)
        lines = [f"- {item.line} {said}" for item, said in pairs]
        parts.append("\n".join(["Not judged:", *lines]))
    if problems or coverage:
        fix = ["To fix:", *(f"- {problem}" for problem in problems)]
        parts.append("\n".join([*fix, coverage]).rstrip())
    return "\n\n".join(parts), 2 if not_judged else 1
