"""The engineer's request to change frozen tests, and what the owner's answer allows."""

import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, cast
from urllib.parse import quote, unquote

from vidhi.core.commands import ALLOW_TEST_CHANGE, RUN_NEXT, is_command
from vidhi.core.github import Comment
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment
from vidhi.core.run_record import read_run_records

# The steps in which the engineer may find a frozen test wrong.
RAISING_STEPS = ("tests", "implement", "fix", "triage", "update")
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

    # The tests of every dispute the owner has not answered.
    waiting: tuple[DisputedTest, ...] = ()
    # The step to run again because the owner just answered its dispute.
    resume: str = ""
    # Fix rounds that went to a dispute the owner allowed, so they are given back.
    returned: int = 0
    # The comments of the fix rounds given back.
    returned_runs: frozenset[int] = frozenset()
    # The files the owner's permission covers, unless it covers every frozen test.
    excused: frozenset[str] = frozenset()
    all_allowed: bool = False


@dataclass
class _Dispute:
    """One dispute comment and what came after it."""

    tests: tuple[DisputedTest, ...]
    runs: list[tuple[str, str, int]]
    # "" while the owner has not answered, then "allowed" or "turned down".
    answer: str = ""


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
    """Read the disputes, the engineer's runs after them and the owner's answers. The permission
    allows every dispute still unanswered, and /run-next turns those down."""
    disputes: list[_Dispute] = []
    all_allowed = False
    for comment in comments:
        if is_approver_comment(comment, by):
            if _allows(comment.body):
                all_allowed = all_allowed or not disputes or _asks_for_all(comment.body)
                _answer(disputes, "allowed")
            elif is_command(comment.body, RUN_NEXT.word):
                _answer(disputes, "turned down")
        elif comment.author in trusted:
            disputes += _read(comment.body, project)
            for run in read_run_records([comment], project=project, trusted=trusted):
                step, outcome = str(run.fields["step"]), str(run.fields["outcome"])
                if step in RAISING_STEPS:
                    for dispute in disputes:
                        dispute.runs.append((step, outcome, comment.id))
    return _standing(disputes, all_allowed)


def _answer(disputes: list[_Dispute], answer: str) -> None:
    """Give this answer to every dispute that has none."""
    for dispute in disputes:
        dispute.answer = dispute.answer or answer


def _allows(body: str) -> bool:
    """Whether the first word of a comment is the permission to change tests."""
    return body.split(maxsplit=1)[:1] == [ALLOW_TEST_CHANGE.word]


def _asks_for_all(body: str) -> bool:
    """Whether the permission names every frozen test, as in /allow-test-change all."""
    return body.split()[1:2] == ["all"]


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
    """Sum up the disputes. Only the latest can need its step run again."""
    allowed = [d for d in disputes if d.answer == "allowed"]
    excused = frozenset(t.file for d in allowed for t in d.tests)
    # The first run after a dispute is the one that raised it.
    given_back = [d.runs[0] for d in allowed if d.runs[:1] and d.runs[0][0] == "fix"]
    returned = len({id(d) for d in allowed if d.runs[:1] and d.runs[0][0] == "fix"})
    returned_runs = frozenset(run[2] for run in given_back)
    waiting = tuple(t for d in disputes if not d.answer for t in d.tests)
    latest = disputes[-1] if disputes else None
    resume = ""
    if latest and latest.answer and not any(o == "ok" for _, o, _ in latest.runs[1:]):
        resume = latest.runs[0][0] if latest.runs else "fix"
        # The merge is pushed by then, so the change to the test is made by a fix.
        resume = "fix" if resume == "update" else resume
    return Standing(waiting, resume, returned, returned_runs, excused, all_allowed)
