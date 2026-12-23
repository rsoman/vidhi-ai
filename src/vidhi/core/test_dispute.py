"""The engineer's request to change frozen tests, and what the owner's answer allows."""

import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, cast
from urllib.parse import quote, unquote

from vidhi.core.commands import ALLOW_TEST_CHANGE
from vidhi.core.github import Comment
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment
from vidhi.core.run_record import read_run_records

# The steps in which the engineer may find a frozen test wrong.
RAISING_STEPS = ("implement", "fix", "triage")
FIELDS = ("test", "file", "change")


@dataclass(frozen=True)
class DisputedTest:
    """One frozen test, its file and what the engineer would change."""

    test: str
    file: str
    change: str


@dataclass(frozen=True)
class Standing:
    """Where the disputes of one PR stand."""

    # The tests of a dispute the owner has not answered.
    waiting: tuple[DisputedTest, ...] = ()
    # The step to run again because the owner just allowed its dispute.
    resume: str = ""
    # Fix rounds that went to a dispute the owner allowed, so they are given back.
    returned: int = 0
    # The files the owner's permission covers, unless it covers every frozen test.
    excused: frozenset[str] = frozenset()
    all_allowed: bool = False


@dataclass
class _Dispute:
    """One dispute comment and what came after it."""

    tests: tuple[DisputedTest, ...]
    runs: list[tuple[str, str]]
    allowed: bool = False


def read_disputed(text: str) -> tuple[DisputedTest, ...]:
    """The tests in the engineer's list, or ValueError saying what is missing."""
    try:
        data: Any = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"The list is not valid JSON: {error}") from error
    if not isinstance(data, list) or not data:
        raise ValueError("Give a list with at least one test.")
    return tuple(_disputed(item) for item in cast(list[Any], data))


def _disputed(item: Any) -> DisputedTest:
    """One entry of the list, with every field filled in."""
    entry = cast(dict[str, Any], item) if isinstance(item, dict) else {}
    values = [" ".join(str(entry.get(name) or "").split()) for name in FIELDS]
    if not all(values):
        raise ValueError("Each entry needs a test, its file and the change you propose.")
    return DisputedTest(*values)


def dispute_comment(tests: Iterable[DisputedTest], *, project: str) -> str:
    """The comment that shows a dispute, with a hidden line the harness reads back."""
    tests = tuple(tests)
    data = quote(json.dumps([vars(t) for t in tests]), safe="")
    listed = "\n".join(f"- `{t.test}` in {t.file}: {t.change}" for t in tests)
    return (
        f"<!-- harness-test-dispute v1 project={project} data={data} -->\n"
        f"**Test dispute.** The engineer asks to change these frozen tests:\n\n{listed}"
    )


def dispute_standing(
    comments: list[Comment], *, project: str, trusted: frozenset[str], by: frozenset[str]
) -> Standing:
    """Read the disputes, the engineer's runs after them and the owner's permissions."""
    disputes: list[_Dispute] = []
    all_allowed = False
    for comment in comments:
        if is_approver_comment(comment, by) and _allows(comment.body):
            all_allowed = all_allowed or not disputes
            for dispute in disputes:
                dispute.allowed = True
        elif comment.author in trusted:
            disputes += _read(comment.body, project)
            runs = read_run_records([comment], project=project, trusted=trusted)
            for run in runs:
                step, outcome = str(run.fields["step"]), str(run.fields["outcome"])
                if disputes and step in RAISING_STEPS:
                    disputes[-1].runs.append((step, outcome))
    return _standing(disputes, all_allowed)


def _allows(body: str) -> bool:
    """Whether the first word of a comment is the permission to change tests."""
    return body.split(maxsplit=1)[:1] == [ALLOW_TEST_CHANGE.word]


def _read(body: str, project: str) -> list[_Dispute]:
    """The dispute a harness comment holds, if it holds one."""
    found: list[_Dispute] = []
    for marker in read_markers(body, kind="test-dispute", project=project):
        try:
            tests = read_disputed(unquote(str(marker.fields["data"])))
        except ValueError:
            continue
        found.append(_Dispute(tests, []))
    return found


def _standing(disputes: list[_Dispute], all_allowed: bool) -> Standing:
    """Sum up the disputes. Only the latest can still wait or need its step run again."""
    excused = frozenset(t.file for d in disputes if d.allowed for t in d.tests)
    returned = sum(1 for d in disputes if d.allowed and d.runs[:1] and d.runs[0][0] == "fix")
    latest = disputes[-1] if disputes else None
    waiting: tuple[DisputedTest, ...] = ()
    resume = ""
    # The first run after a dispute is the one that raised it.
    if latest and not latest.allowed and len(latest.runs) <= 1:
        waiting = latest.tests
    if latest and latest.allowed and not any(o == "ok" for _, o in latest.runs[1:]):
        resume = latest.runs[0][0] if latest.runs else "fix"
    return Standing(waiting, resume, returned, excused, all_allowed)
