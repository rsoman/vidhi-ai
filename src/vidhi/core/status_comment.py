"""The words of a run's name and of the status comment."""

from vidhi.core.github import Comment
from vidhi.core.markers import read_markers
from vidhi.core.steps import NEXT_AFTER, STEP_NAMES
from vidhi.core.team_message import DONE, WORKING, YOUR_TURN

HEADING = "**Team status**"


def marker(project: str) -> str:
    """The hidden line that marks the harness's status comment."""
    return f"<!-- harness-status v1 project={project} -->"


def totals_marker(project: str) -> str:
    """The hidden line that marks the line above it as the ticket's totals."""
    return f"<!-- harness-totals v1 project={project} -->"


def status_body(text: str, totals: str, project: str) -> str:
    """The whole status comment: the status text, the totals line when there is one, and the
    hidden lines."""
    below = f"\n\n{totals}\n{totals_marker(project)}" if totals else ""
    return f"{text}{below}\n{marker(project)}"


def status_parts(body: str, project: str) -> tuple[str, str]:
    """The status text and the totals line ("" when none) of a status comment."""
    lines = body.rstrip().splitlines()[:-1]
    if totals_marker(project) not in lines:
        return "\n".join(lines), ""
    at = lines.index(totals_marker(project))
    return "\n".join(lines[: at - 1]).rstrip(), lines[at - 1]


def is_status(
    comment: Comment, *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> bool:
    """Whether the harness wrote this status comment. An approver's comment that quotes it is
    not one."""
    own = comment.author in trusted and comment.author not in approvers
    ends = comment.body.rstrip().endswith(marker(project))
    return own and ends and bool(read_markers(comment.body, kind="status", project=project))


def run_title_text(number: int, step: str, round_number: int) -> str:
    """The name of a run that does a step, with the round from the second time on."""
    again = f", round {round_number}" if round_number > 1 else ""
    return f"#{number}: {STEP_NAMES[step]}{again}"


def running_text(step: str, run_url: str) -> str:
    """What the team does now and what normally follows."""
    link = f" ([run]({run_url}))" if run_url else ""
    follows = NEXT_AFTER.get(step, "")
    after = f"\nNext: {follows}" if follows else ""
    return f"{WORKING}\n\n{HEADING}\n\nNow: {STEP_NAMES[step]}{link}{after}"


def waiting_text(url: str) -> str:
    """The team waits for the owner; url is the message that says what to do."""
    return f"{YOUR_TURN}\n\n[See what to do]({url})\n\n{HEADING}"


def behind_text(number: int | None) -> str:
    """The feature waits its turn, behind the named one when there is one."""
    where = f"behind #{number}" if number else "for its turn"
    return f"{WORKING}\n\n{HEADING}\n\nWaiting {where}."


def stopped_text(url: str = "") -> str:
    """No step runs; url is the message that says why, when there is one."""
    what = f"[See what to do]({url})" if url else "Reopen the issue or PR to go on."
    return f"{YOUR_TURN}\n\n{what}\n\n{HEADING}"


def done_text() -> str:
    """The ticket is merged and nothing asks the owner to act."""
    return f"{DONE}\n\n{HEADING}"
