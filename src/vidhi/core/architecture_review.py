"""The architecture review's other rules: which source files count, the markers and texts the review
leaves on GitHub, the `/raise` command, and when a reminder is due.

Why pure functions: a review costs a whole run of Claude, so the rules around it are kept free of
GitHub and Claude and tested on plain data. The report's own format and its checks are in
vidhi.core.architecture_report.
"""

import re
from collections.abc import Sequence
from pathlib import PurePosixPath

from vidhi.core.commands import owner_command_pattern
from vidhi.core.paths import matches

# Files that count as source code: the review reads every one of them. Documents, lock files, data
# and key files are left out (a key file is also one no role may read).
SOURCE_SUFFIXES = frozenset(
    {
        ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".cs",
        ".rb", ".php", ".swift", ".sh", ".sql", ".css", ".scss", ".vue", ".svelte",
    }
)  # fmt: skip

DRAFT_KIND = "architecture-report"
DRAFT_MARKER = "<!-- harness-architecture-report v1 project={project} -->"
REVIEW_KIND = "architecture-review"
REMINDER_KIND = "architecture-reminder"
RAISED_KIND = "architecture-raised"
REFUSED_HEADING = "## Refused report (not a complete report)"

RAISE_LINE = re.compile(r"^/raise\b(.*)$")
FINDING_ID = re.compile(r"A\d+")


def source_files(tracked: list[str], secrets: tuple[str, ...] = ()) -> list[str]:
    """The tracked files the review must read: code suffixes only, never a secret file.

    Why leave out secrets: no role may read them, so a count that included them could never be met.
    """
    return [
        path
        for path in tracked
        if PurePosixPath(path).suffix in SOURCE_SUFFIXES and matches(path, secrets) is None
    ]


def review_marker(
    project: str, state: str, *, files: int | None = None, previous: int | None = None
) -> str:
    """The machine-readable first line of a report issue (previous: the earlier report's number)."""
    extra = (f" files={files}" if files is not None else "") + (
        f" previous={previous}" if previous is not None else ""
    )
    return f"<!-- harness-{REVIEW_KIND} v1 project={project} state={state}{extra} -->"


def final_body(  # noqa: PLR0913 (each value is a separate part of the body)
    project: str,
    text: str,
    *,
    total: int,
    previous: int | None,
    dropped: list[str],
    not_read: Sequence[str] = (),
) -> str:
    """The finished report as the issue body: marker, the report, the files not read and what
    was dropped."""
    body = f"{review_marker(project, 'complete', files=total, previous=previous)}\n{text.strip()}\n"
    if not_read:
        body += f"\nFiles not read, as the harness works them out: {', '.join(not_read)}.\n"
    if dropped:
        body += f"\nLeft out for giving no evidence: {', '.join(dropped)}.\n"
    return body


def unfinished_body(project: str, reason: str, refused: str = "") -> str:
    """The issue body of a review that did not finish: what happened and, when the harness refused
    a posted report, that report under a heading that says so."""
    marker = review_marker(project, "unfinished")
    body = f"{marker}\nThe architecture review did not finish: {reason}\n\n"
    if not refused:
        return body + "No report was posted. Start another review when the cause is fixed.\n"
    return (
        body
        + "Start another review when the cause is fixed.\n\n"
        + f"{REFUSED_HEADING}\n\n{refused.strip()}\n"
    )


def parse_raise(body: str) -> tuple[str, ...] | None:
    """The finding ids of a `/raise A2 A5` comment, () when none are named, None when the first
    line is not that command (a command inside a sentence does nothing)."""
    lines = body.strip().splitlines()
    match = RAISE_LINE.match(lines[0].strip()) if lines else None
    if match is None or (match.group(1) and not match.group(1)[0].isspace()):
        return None
    return tuple(FINDING_ID.findall(match.group(1)))


# A zero-width space: invisible, but it stops GitHub reading `@name`, `#12`, `<!--` or `![` as the
# thing it looks like.
ZWSP = "\u200b"


def defuse_report(text: str) -> str:
    """A report's text made safe to publish: no mention that notifies, no image, no harness marker.

    Why: the report is written by an agent that read code, which may hold text meant to steer it.
    Issue links (`#40`) stay, since a report points at its earlier report; everything else that
    could notify, load a picture from elsewhere or forge a marker is broken with a zero-width space.
    """
    text = text.replace("<!--", f"<!{ZWSP}--").replace("![", f"!{ZWSP}[")
    return re.sub(r"@(?=\w)", f"@{ZWSP}", text)


def quote_finding(text: str) -> str:
    """A finding's text made safe to repeat in a new issue.

    Why: besides what defuse_report breaks, a quoted finding must not link issues (`#12`) or spell
    an approver command; a zero-width space breaks each without changing how it reads.
    """
    text = re.sub(r"#(?=\d)", f"#{ZWSP}", defuse_report(text))
    return owner_command_pattern().sub(lambda m: m.group(0)[0] + ZWSP + m.group(0)[1:], text)


def reminder_due(rank: int, every: int) -> bool:
    """Whether the PR that is number `rank` among those merged since the last review is a multiple
    of `every`. Ranks start at 1; 0 means the PR is not among them."""
    return rank > 0 and rank % every == 0


def release_due(*, last_review: str | None, last_release: str | None) -> bool:
    """Whether a release being prepared needs a review first.

    A review is due when none ran since the previous release (times are ISO 8601 in UTC, so they
    compare as text). With no review ever, one is due; with no earlier release, any review counts.
    """
    if last_review is None:
        return True
    return last_release is not None and last_review < last_release
