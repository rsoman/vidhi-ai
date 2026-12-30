"""Decides whether the review and QA after a fix may look at the fix only, and words the notice."""

from dataclasses import dataclass

from vidhi.core.ledger import Ledger
from vidhi.core.markers import Marker
from vidhi.core.steps import PLAN_CHALLENGE

# The steps whose check may be scoped, and what each calls its report.
REPORTS = {"review": "summary", "qa": "report"}
NEVER_CHECKED = {
    "review": "Full check: the review has not read this PR before.",
    "qa": "Full check: QA has not signed off this PR before.",
}
UNCHANGED = "Full check: the PR has not changed since the last check."
NO_FINDING = "Full check: the fix answered no finding the harness recorded."
READING = (
    "A problem in the changed lines or the code they affect is a finding as usual. Raise a problem "
    "anywhere else only when it is a real bug or a security hole."
)


@dataclass(frozen=True)
class Scope:
    """How big the next review or QA is. line is what its report starts with, empty when nothing
    needs saying."""

    small: bool
    line: str
    start: str
    end: str
    answered: tuple[str, ...]


def answered_by(ledger: Ledger) -> tuple[str, ...]:
    """The ids of the findings a fix run is asked to answer: the code's findings that are accepted
    or upheld."""
    return tuple(
        f.id
        for f in ledger.findings
        if f.status in ("accepted", "upheld") and f.step != PLAN_CHALLENGE
    )


def fix_fields(step: str, ledger: Ledger) -> tuple[str, ...]:
    """The extra fields a fix run's record holds: the findings it was asked to answer."""
    ids = answered_by(ledger) if step == "fix" else ()
    return (f"answered={','.join(ids)}",) if ids else ()


def scope_of(step: str, records: list[Marker], ledger: Ledger, head: str) -> Scope:
    """The size of the check this step is about to make, from the run records and the findings."""
    ok = [i for i, r in enumerate(records) if r.fields["step"] == step and _ended_well(r)]
    since = records[ok[-1] + 1 :] if ok else records
    start = str(records[ok[-1]].fields.get("head", "")) if ok else ""
    fixes = [r for r in since if r.fields["step"] == "fix"]
    if head and start == head:
        return _full(UNCHANGED)
    if not fixes or _rebuilt_after_a_check(records, ok[-1] if ok else -1):
        return _full("")
    known = {f.id for f in ledger.findings}
    answered = tuple(i for i in _answered_in(fixes) if i in known)
    if not any(_ended_well(r) for r in fixes):
        return _full("")
    blocking = [i for i in answered if _is_blocking(ledger, i)]
    if blocking:
        names = ", ".join(blocking)
        return _full(f"Full check: {names} {'is' if len(blocking) == 1 else 'are'} blocking.")
    if start in ("", "none"):
        return _full(NEVER_CHECKED[step])
    if not answered:
        return _full(NO_FINDING)
    line = f"Scoped check of the fix for {', '.join(answered)}, commits {start[:7]} to {head[:7]}."
    return Scope(True, line, start, head, answered)


def scope_notice(step: str, scope: Scope) -> str:
    """The words added to the prompt of a review or QA, empty when there is nothing to add."""
    if not scope.line:
        return ""
    report = REPORTS[step]
    if not scope.small:
        return f"\nCheck scope: full. Start your {report} with this line: {scope.line}"
    ids = ", ".join(scope.answered)
    widen = (
        f"When the fix reaches beyond {ids}, do a full check instead and start your {report} with "
        f"this line: Full check: the fix reaches beyond {ids}."
    )
    what = _qa_reading(scope) if step == "qa" else _review_reading()
    return (
        f"\nCheck scope: scoped. Start your {report} with this line: {scope.line}\n{what} "
        f"{READING} {widen}"
    )


def _review_reading() -> str:
    """What a scoped review reads."""
    return (
        "Read the changes of those commits and the code they affect (what calls them, what they "
        "call and the tests of them), and leave the rest of the PR unread."
    )


def _qa_reading(scope: Scope) -> str:
    """What a scoped QA does."""
    return (
        "Run every automated test. Probe only where the fix changed code. Sign off each criterion "
        "that the changes or the code they affect touch (what calls them, what they call and the "
        f'tests of them). Mark every other criterion "Carried over from {scope.start[:7]}", or '
        "from the commit its own earlier row names. A criterion whose earlier sign-off did not "
        "pass is checked in full and named."
    )


def _rebuilt_after_a_check(records: list[Marker], last_ok: int) -> bool:
    """Whether the code was built again after a review or QA looked at it, since this step last
    ended well."""
    checked = [i for i, r in enumerate(records) if r.fields["step"] in REPORTS and _ended_well(r)]
    built = [i for i, r in enumerate(records) if r.fields["step"] == "implement" and _ended_well(r)]
    return any(i > last_ok and any(c < i for c in checked) for i in built)


def _full(line: str) -> Scope:
    """A full check, with what its report starts with."""
    return Scope(False, line, "", "", ())


def _ended_well(record: Marker) -> bool:
    """Whether the run ended well."""
    return record.fields["outcome"] == "ok"


def _answered_in(fixes: list[Marker]) -> tuple[str, ...]:
    """Every finding these fix runs were asked to answer, once each, in the order they came."""
    ids: list[str] = []
    for record in fixes:
        for found in str(record.fields.get("answered", "")).split(","):
            if found and found not in ids:
                ids.append(found)
    return tuple(ids)


def _is_blocking(ledger: Ledger, finding_id: str) -> bool:
    """Whether the findings list says this finding blocks."""
    return any(f.id == finding_id and f.blocking for f in ledger.findings)
