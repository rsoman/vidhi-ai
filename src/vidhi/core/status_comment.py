"""The words of a run's name and of the status comment."""

from vidhi.core.steps import NEXT_AFTER, STEP_NAMES

HEADING = "**Team status**"


def marker(project: str) -> str:
    """The hidden line that marks the harness's status comment."""
    return f"<!-- harness-status v1 project={project} -->"


def run_title_text(number: int, step: str, round_number: int) -> str:
    """The name of a run that does a step, with the round from the second time on."""
    again = f", round {round_number}" if round_number > 1 else ""
    return f"#{number}: {STEP_NAMES[step]}{again}"


def running_text(step: str, run_url: str) -> str:
    """What the team does now and what normally follows."""
    link = f" ([run]({run_url}))" if run_url else ""
    follows = NEXT_AFTER.get(step, "")
    after = f"\nNext: {follows}" if follows else ""
    return f"{HEADING}\n\nNow: {STEP_NAMES[step]}{link}{after}"


def waiting_text(url: str) -> str:
    """The team waits for the owner; url is the message that says what to do."""
    return f"{HEADING}\n\nWaiting for you. [See what to do]({url})"


def behind_text(number: int | None) -> str:
    """The feature waits its turn, behind the named one when there is one."""
    where = f"behind #{number}" if number else "for its turn"
    return f"{HEADING}\n\nWaiting {where}."


def stopped_text(url: str = "") -> str:
    """No step runs; url is the message that says why, when there is one."""
    why = f" [Why]({url})" if url else ""
    return f"{HEADING}\n\nStopped.{why}"
