"""Reads a test report and says, for one kind of test, whether each failure is an expected one."""

import re
from dataclasses import dataclass
from xml.etree import ElementTree

from vidhi.core.runners import Runner

RAN_NONE = "the tool ran no test in this file."
NO_REPORT = "No report for {path} ({label}). Check the report setting of this kind of test."
# An exception's name at the start of a message, such as "ModuleNotFoundError: ...".
ERROR_NAME = re.compile(r"([A-Za-z_][\w.]*(?:Error|Exception))\b")


@dataclass(frozen=True)
class Case:
    """One test in a report: how it ended and what the tool said about it."""

    name: str
    outcome: str  # "passed", "failed", "error" or "skipped"
    type: str = ""
    message: str = ""
    text: str = ""


def read_cases(xml: str) -> list[Case] | None:
    """Every test in a report, or None when the text is not a report."""
    try:
        root = ElementTree.fromstring(xml)  # noqa: S314 (the report of our own test run)
    except ElementTree.ParseError:
        return None
    return [_case(element) for element in root.iter("testcase")]


def unexpected(case: Case, kind: Runner) -> str | None:
    """Why a new test did not fail as it should, or None when it did."""
    if case.outcome == "passed":
        return "already passes; a new test must fail before the code exists"
    if case.outcome == "skipped":
        return "skipped; a new test must run and fail"
    if case.outcome == "error" and not kind.errors_expected:
        return f"error outside the test body ({_summary(case)})"
    if _marked(case, kind):
        return None
    return f"not an expected failure ({_reported(case)}). Expected: {_marks(kind)}."


def _case(element: ElementTree.Element) -> Case:
    """Read one test. Class and name together, so test_it in two classes stays apart."""
    classname, name = element.get("classname", ""), element.get("name", "?")
    full = f"{classname}.{name}" if classname else name
    for tag, outcome in (("error", "error"), ("skipped", "skipped"), ("failure", "failed")):
        found = element.find(tag)
        if found is not None:
            kind, message = found.get("type", ""), found.get("message", "")
            return Case(full, outcome, kind, message, found.text or "")
    return Case(full, "passed")


def _marked(case: Case, kind: Runner) -> bool:
    """Whether the kind of failure, or its message, starts with one of the marks. Capitals do not
    matter."""
    pairs = ((case.type, kind.expected_types), (case.message, kind.expected_messages))
    return any(
        said.lower().startswith(mark.lower()) for said, marks in pairs for mark in marks if mark
    )


def _summary(case: Case) -> str:
    """The failure's message, or else the last line of its trace, cut to 200 characters."""
    lines = case.text.strip().splitlines()
    said = case.message or (lines[-1] if lines else "")
    return said.splitlines()[0][:200] if said else ""


def _reported(case: Case) -> str:
    """What the tool said the failure was: its kind, else the error named in the message."""
    if case.type:
        return case.type
    found = ERROR_NAME.match(case.message)
    return found[1] if found else _summary(case)


def _marks(kind: Runner) -> str:
    """The marks looked for, in words."""
    words = list(kind.expected_types)
    starts = [f'"{mark}"' for mark in kind.expected_messages if mark not in words]
    if starts:
        words.append("a message starting " + " or ".join(starts))
    return ", or ".join((", ".join(words[:-1]), words[-1])) if len(words) > 1 else "".join(words)
