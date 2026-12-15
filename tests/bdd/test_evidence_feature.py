"""Step definitions for features/evidence.feature (spec 002 AC16, AC19)."""

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from vidhi.core.evidence import admit
from vidhi.core.ledger import Finding

scenarios("evidence.feature")


def make(
    rule: str | None,
    *,
    file: str | None = None,
    line: int | None = None,
    bug: bool = False,
    repro: str | None = None,
    security: bool = False,
    confidence: str = "high",
) -> Finding:
    return Finding(
        id="R1",
        step="review",
        round=1,
        blocking=True,
        confidence=confidence,  # pyright: ignore[reportArgumentType]
        rule=rule,
        file=file,
        line_start=line,
        line_end=line,
        evidence="example evidence",
        bug=bug,
        security=security,
        repro=repro,
    )


@pytest.fixture
def changed() -> dict[str, list[tuple[int, int]]]:
    return {}


@given("a blocking finding citing no rule", target_fixture="finding")
def no_rule() -> Finding:
    return make(None)


@given(
    parsers.parse('a blocking bug finding citing "{rule}" without a repro'),
    target_fixture="finding",
)
def bug_without_repro(rule: str) -> Finding:
    return make(rule, bug=True)


@given(
    parsers.parse('a blocking finding citing "{rule}" with low confidence'),
    target_fixture="finding",
)
def low_confidence(rule: str) -> Finding:
    return make(rule, confidence="low")


@given(
    parsers.parse('a blocking finding citing "{rule}" on "{file}" line {line:d}'),
    target_fixture="finding",
)
def on_line(rule: str, file: str, line: int) -> Finding:
    return make(rule, file=file, line=line)


@given(
    parsers.parse('a blocking bug finding citing "{rule}" on "{file}" line {line:d} with a repro'),
    target_fixture="finding",
)
def bug_with_repro_on_line(rule: str, file: str, line: int) -> Finding:
    return make(rule, file=file, line=line, bug=True, repro="POST /words with '' returns 500")


@given(
    parsers.parse('a blocking security finding citing "{rule}" on "{file}" line {line:d}'),
    target_fixture="finding",
)
def security_on_line(rule: str, file: str, line: int) -> Finding:
    return make(rule, file=file, line=line, security=True)


@given(parsers.parse('a blocking finding citing "{rule}"'), target_fixture="finding")
def with_rule(rule: str) -> Finding:
    return make(rule)


@given(parsers.parse('the fixes changed "{file}" lines {start:d} to {end:d}'))
def fixes_changed(
    changed: dict[str, list[tuple[int, int]]], file: str, start: int, end: int
) -> None:
    changed.setdefault(file, []).append((start, end))


@when(parsers.parse("the harness admits it in round {number:d}"), target_fixture="admitted")
def admits(finding: Finding, number: int, changed: dict[str, list[tuple[int, int]]]) -> Finding:
    return admit(finding, round_number=number, changed=changed)


@then("it is non-blocking")
def non_blocking(admitted: Finding) -> None:
    assert not admitted.blocking


@then("it is blocking")
def is_blocking(admitted: Finding) -> None:
    assert admitted.blocking, admitted.note


@then(parsers.parse('its note mentions "{text}"'))
def note_mentions(admitted: Finding, text: str) -> None:
    assert text in admitted.note
