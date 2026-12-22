"""The other rules of the architecture review: which files count, the texts left on GitHub and the
/raise command.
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
RAISED_KIND = "architecture-raised"
REFUSED_HEADING = "## Refused report (not a complete report)"

RAISE_LINE = re.compile(r"^/raise\b(.*)$")
FINDING_ID = re.compile(r"A\d+")


def source_files(tracked: list[str], secrets: tuple[str, ...] = ()) -> list[str]:
    """The tracked code files the review must read. Secret files are left out, because no role may
    read them.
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
    """Make a report safe to publish, so it cannot notify anyone, load a picture or fake a harness
    note. An agent wrote it from code that may try to steer it.
    """
    text = text.replace("<!--", f"<!{ZWSP}--").replace("![", f"!{ZWSP}[")
    return re.sub(r"@(?=\w)", f"@{ZWSP}", text)


def quote_finding(text: str) -> str:
    """Make a finding safe to copy into an issue, so it links no issue and gives no command."""
    text = re.sub(r"#(?=\d)", f"#{ZWSP}", defuse_report(text))
    return owner_command_pattern().sub(lambda m: m.group(0)[0] + ZWSP + m.group(0)[1:], text)
