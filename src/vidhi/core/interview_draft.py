"""The draft of an interview on GitHub: the file the product owner writes, the comment the harness
posts from it, and reading that comment back when the approver asks to create.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, cast
from urllib.parse import quote, unquote

from vidhi.core.commands import CREATE
from vidhi.core.issue_shape import shape_problems
from vidhi.core.labels import LABELS
from vidhi.core.markers import read_markers
from vidhi.core.secret_scan import mask

# The kind of the hidden line that ends a draft comment.
DRAFT_KIND = "interview-draft"

# The kind of the hidden line on a copy of the title and body the issue had before.
ORIGINAL_KIND = "interview-original"

# The hidden line before each body, so the body can be cut out of the comment.
BODY_STARTS = "<!-- harness-interview-body -->\n"

# A hidden line of the harness, with any spacing the reader accepts, and one that was spoilt.
HIDDEN = re.compile(r"(<!--\s*harness)-")
SPOILT = re.compile(r"(<!--\s*harness)\u2010")

# The longest title GitHub allows on an issue.
LONGEST_TITLE = 256

# Room left below GitHub's limit of 65,536 characters for one comment.
LONGEST_COMMENT = 65_000
LONGEST_PART = 60_000

# The one label of these that every issue of a draft must have.
KINDS = ("feature", "bug")

# Labels of the harness that a draft may still give: they start nothing.
HARMLESS = frozenset({*KINDS, "screens", "follow-up"})


class DraftError(Exception):
    """The draft file cannot be read."""


@dataclass(frozen=True)
class DraftIssue:
    """One issue of a draft. milestone is its name, or "" when the draft names none."""

    title: str
    body: str
    labels: tuple[str, ...]
    milestone: str = ""


@dataclass(frozen=True)
class Draft:
    """The issues the interview ends in, and how many questions were asked."""

    issues: tuple[DraftIssue, ...]
    questions: int = 0


def parse_draft(text: str) -> Draft:
    """The draft in the product owner's file, with anything that looks like a secret masked."""
    try:
        data = cast(dict[str, Any], json.loads(text))
        issues = tuple(_parse_issue(item) for item in data["issues"])
        questions = int(data.get("questions", 0))
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise DraftError(f"the draft file is not as expected: {error!r}") from error
    if not issues:
        raise DraftError("the draft holds no issue")
    return Draft(issues, questions)


def _parse_issue(item: dict[str, Any]) -> DraftIssue:
    """One issue of the draft file."""
    title = mask(" ".join(str(item["title"]).split()))
    body = mask(str(item["body"]).replace("\r\n", "\n"))
    if not title or not body.strip():
        raise DraftError("every issue needs a title and a body")
    labels = tuple(str(label) for label in item["labels"])
    return DraftIssue(title, body, labels, str(item.get("milestone") or ""))


def draft_problems(
    draft: Draft, labels: frozenset[str], milestones: frozenset[str], project: str
) -> list[str]:
    """Everything that stops this draft from being used, in plain words."""
    problems: list[str] = []
    for issue in draft.issues:
        if len(issue.title) > LONGEST_TITLE:
            problems.append(f"The title '{issue.title[:40]}...' is too long; shorten it.")
        if sum(label in KINDS for label in issue.labels) != 1:
            problems.append(f"'{issue.title}' needs exactly one of the labels feature and bug.")
        for label in issue.labels:
            if (label in LABELS or label.startswith("ai:")) and label not in HARMLESS:
                problems.append(f"The harness owns the label `{label}`; leave it out.")
            elif label not in labels:
                problems.append(f"There is no label `{label}`.")
        if issue.milestone and issue.milestone not in milestones:
            problems.append(f"There is no open milestone `{issue.milestone}`.")
        shape = shape_problems(issue.body)
        if shape:
            problems.append(f"'{issue.title}': {'; '.join(shape)}.")
    if len(draft_comment(draft, project)) > LONGEST_COMMENT:
        problems.append("The draft is too long for one comment; make it shorter.")
    return problems


def quoted(text: str) -> str:
    """The text with the harness's hidden lines spoilt, so none of them counts in a comment."""
    return HIDDEN.sub("\\1\u2010", text)


def _restored(text: str) -> str:
    """The text as it was before quoted."""
    return SPOILT.sub(r"\1-", text)


def draft_comment(draft: Draft, project: str) -> str:
    """The comment that shows the draft. What it shows is what the create command will use."""
    parts = [f"The draft. Comment `{CREATE.word}` to put it on this issue, or say what to change."]
    listed: list[dict[str, Any]] = []
    total = len(draft.issues)
    for number, issue in enumerate(draft.issues, start=1):
        shown = quoted(issue.body)
        where = "this issue" if number == 1 else "a new issue"
        parts.append(
            f"### Draft {number} of {total}, for {where}\n\n"
            f"**Title:** {quoted(issue.title)}\n"
            f"**Labels:** {', '.join(issue.labels)}\n"
            f"**Milestone:** {issue.milestone or 'none named'}\n\n"
            f"{BODY_STARTS}{shown}"
        )
        listed.append(
            {
                "title": issue.title,
                "labels": list(issue.labels),
                "milestone": issue.milestone,
                "length": len(shown),
            }
        )
    data = quote(json.dumps({"questions": draft.questions, "issues": listed}), safe="")
    marker = (
        f"<!-- harness-{DRAFT_KIND} v1 project={project} data={data} sum={_check_sum(draft)} -->"
    )
    return "\n\n".join([*parts, marker])


def _check_sum(draft: Draft) -> str:
    """A short fingerprint of the draft, to tell a comment that was changed."""
    text = json.dumps([[i.title, i.body, list(i.labels), i.milestone] for i in draft.issues])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def read_draft(body: str, project: str) -> Draft | None:
    """The draft a comment shows, or None when it holds none or was changed since it was posted."""
    markers = read_markers(body, kind=DRAFT_KIND, project=project)
    if not markers or "data" not in markers[-1].fields:
        return None
    try:
        data = cast(dict[str, Any], json.loads(unquote(str(markers[-1].fields["data"]))))
        issues: list[DraftIssue] = []
        end = 0
        for item in data["issues"]:
            start = body.index(BODY_STARTS, end) + len(BODY_STARTS)
            end = start + int(item["length"])
            issues.append(
                DraftIssue(
                    str(item["title"]),
                    _restored(body[start:end]),
                    tuple(item["labels"]),
                    str(item["milestone"]),
                )
            )
        draft = Draft(tuple(issues), int(data["questions"]))
    except (ValueError, KeyError, TypeError):
        return None
    return draft if _check_sum(draft) == markers[-1].fields.get("sum") else None


def original_comments(title: str, body: str, project: str, *, draft_id: int) -> list[str]:
    """The comments that keep the title and body the issue has now, in as many parts as needed."""
    # Masked here, so that posting the comment cannot mask away its own hidden line.
    text = quoted(mask(f"Title: {title}\n\n{body}"))
    chunks = [text[at : at + LONGEST_PART] for at in range(0, len(text), LONGEST_PART)]
    return [
        f"The title and body before the interview:\n\n(part {number} of {len(chunks)})\n\n"
        f"{chunk}\n\n<!-- harness-{ORIGINAL_KIND} v1 project={project} draft={draft_id} "
        f"part={number} of={len(chunks)} -->"
        for number, chunk in enumerate(chunks, start=1)
    ]
