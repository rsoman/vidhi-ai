"""Hidden lines in PR comments that the harness reads: <!-- harness-<kind> v1 project=<id> key=value
--> A wrong or incomplete one is ignored.
"""

import re
from dataclasses import dataclass

MARKER = re.compile(r"<!--\s*harness-([a-z-]+)\s+v1\s+([^>]*?)\s*-->")
PAIR = re.compile(r"([a-z_]+)=(\S+)")

# Required fields and their types, per marker kind.
SCHEMAS: dict[str, dict[str, type]] = {
    "review": {"blocking": int, "nonblocking": int},
    "qa": {"blocking": int, "nonblocking": int},
    "spec-review": {"blocking": int, "nonblocking": int},
    "test-review": {"blocking": int, "nonblocking": int},
    "bug-check": {"blocking": int, "nonblocking": int},
    "walkthrough": {"head": str},
    # The proposed risks the owner was shown.
    "risks": {"ids": str},
    "run": {"role": str, "step": str, "round": int, "outcome": str},
    # The harness's reply to an owner command names the comment it answered.
    "command": {"comment": int},
    # The pin of an approved design names the design and the approval by their comment ids.
    "design-pin": {"design": int, "approval": int},
    # The pin of an approved plan names the plan run and the approval by their comment ids.
    "plan-pin": {"plan": int, "approval": int},
    # The reply that a request to revise reopens an approved plan.
    "reopen": {"comment": int},
    # The engineer's report that the approved plan is wrong.
    "plan-problem": {"reason": str},
    # The question about a gap the build found in the plan.
    "gap": {"costly": str},
    # The frozen tests the engineer asks to change.
    "test-dispute": {"data": str},
    # The commit a spec approval was given for.
    "spec-pin": {"approval": int, "head": str, "specs": str},
    # An architecture review's report issue: running, complete or unfinished.
    "architecture-review": {"state": str},
    # The answer to /raise for one finding.
    "architecture-raised": {"finding": str, "issue": int},
    # Triage's question about a risk that was accepted earlier: its presence is all that counts.
    "accepted-risk": {},
    # The product owner's draft in an interview on GitHub: its presence is all that counts.
    "interview-draft": {},
    # The harness's own comments, one of each per PR: how the new tests fail, and the code nobody
    # explained.
    "red-output": {},
    "explanations": {},
    # How many questions the issue step or the spec step asked about an issue.
    "questions": {"step": str, "count": int},
    # A question about a part of a plan, the owner's answer to it, and that answer taken back.
    "part": {"question": int, "finding": str},
    "part-answer": {"comment": int, "question": int, "finding": str, "option": str},
    "part-hold": {"question": int},
    # Choices kept back for their challenge, and that they have been asked.
    "choices": {"data": str},
    "choices-done": {"comment": int},
    "choices-failed": {},
    # A plan run that may change the spec, and that a criterion did change.
    "plan-work": {"commit": str},
    "plan-lapse": {},
}
# Fields that may be missing (records written before they existed), but must be whole numbers
# when present.
OPTIONAL_INTS: dict[str, tuple[str, ...]] = {
    "run": ("turns", "duration_s", "in", "out", "cache_read", "cache_write", "fix"),
    "architecture-review": ("files", "previous"),
}


@dataclass(frozen=True)
class Marker:
    """One valid marker: its kind (review, qa...), project id, and typed fields."""

    kind: str
    project: str
    fields: dict[str, int | float | str]


def read_markers(text: str, *, kind: str, project: str) -> list[Marker]:
    """Every valid marker of this kind and project in the text, in order."""
    found: list[Marker] = []
    for match in MARKER.finditer(text):
        if match.group(1) != kind:
            continue
        pairs = dict(PAIR.findall(match.group(2)))
        if pairs.pop("project", None) != project:
            continue
        fields = _typed(pairs, SCHEMAS.get(kind, {}), OPTIONAL_INTS.get(kind, ()))
        if fields is not None:
            found.append(Marker(kind=kind, project=project, fields=fields))
    return found


def _typed(
    pairs: dict[str, str], schema: dict[str, type], optional_ints: tuple[str, ...]
) -> dict[str, int | float | str] | None:
    """A hidden line's fields with numbers converted, or None if one is missing or bad."""
    fields: dict[str, int | float | str] = dict(pairs)
    for name in optional_ints:
        if name in pairs:
            if not _whole_number(pairs[name]):
                return None
            fields[name] = int(pairs[name])
    for name, kind in schema.items():
        raw = pairs.get(name)
        if raw is None:
            return None
        if kind is int:
            if not _whole_number(raw):
                return None
            fields[name] = int(raw)
    return fields


def _whole_number(text: str) -> bool:
    """Whether text is a whole number written with the digits 0 to 9 only."""
    return text.isascii() and text.isdigit()


def read_ledger(text: str, *, project: str) -> Marker | None:
    """The first findings list of this project found in the text, if any."""
    markers = read_markers(text, kind="ledger", project=project)
    return markers[0] if markers else None
