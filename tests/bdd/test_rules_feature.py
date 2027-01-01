"""Step definitions for features/rules.feature (spec 001 AC5 to AC8, AC10; ADR 0001 section 4)."""

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from vidhi.core.rules import Rule, RulesError, missing_stack, render, resolve_rules, rules_hash

scenarios("rules.feature")


@pytest.fixture
def setup(tmp_path: Path) -> dict[str, object]:
    generic = tmp_path / "plugin" / "rules"
    project = tmp_path / "project"
    (project / ".harness" / "rules").mkdir(parents=True)
    return {"generic": generic, "project": project, "stack": ()}


def _quoted(text: str) -> list[str]:
    return [part for i, part in enumerate(text.split('"')) if i % 2 == 1]


@given(parsers.parse("generic rules {names}"))
def generic_rules(setup: dict[str, object], names: str) -> None:
    generic = setup["generic"]
    assert isinstance(generic, Path)
    for name in _quoted(names):
        path = generic / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"Generic {name}\n", encoding="utf-8")


@given(parsers.parse('the project names the stack "{stack}"'))
def project_stack(setup: dict[str, object], stack: str) -> None:
    setup["stack"] = tuple(item.strip() for item in stack.split(","))


@given(parsers.parse('the project rule "{name}" says "{text}"'))
def project_rule(setup: dict[str, object], name: str, text: str) -> None:
    project = setup["project"]
    assert isinstance(project, Path)
    path = project / ".harness" / "rules" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{text}\n", encoding="utf-8")


def _places(setup: dict[str, object]) -> tuple[Path, Path, tuple[str, ...]]:
    """The generic rules, the project and its technologies."""
    generic, project, stack = setup["generic"], setup["project"], setup["stack"]
    assert isinstance(generic, Path) and isinstance(project, Path) and isinstance(stack, tuple)
    return generic, project, stack  # pyright: ignore[reportUnknownVariableType]


def _resolve(setup: dict[str, object], role: str) -> list[Rule]:
    generic, project, stack = setup["generic"], setup["project"], setup["stack"]
    assert isinstance(generic, Path) and isinstance(project, Path) and isinstance(stack, tuple)
    return resolve_rules(generic, project, stack, role)  # pyright: ignore[reportUnknownArgumentType]


@when(parsers.parse('the rules for "{role}" are resolved'))
def resolved(setup: dict[str, object], role: str) -> None:
    try:
        setup["rules"] = _resolve(setup, role)
    except RulesError as error:
        setup["error"] = str(error)


@when(parsers.parse('the rules for "{role}" are printed'))
def printed(setup: dict[str, object], role: str) -> None:
    rules = _resolve(setup, role)
    setup["output"] = render(rules, missing_stack(*_places(setup)))


@when(parsers.parse('the rules for "{role}" are resolved twice'))
def resolved_twice(setup: dict[str, object], role: str) -> None:
    setup["hashes"] = (rules_hash(_resolve(setup, role)), rules_hash(_resolve(setup, role)))


@when(
    parsers.parse('the rules for "{role}" are resolved twice with a project rule edited in between')
)
def resolved_twice_edited(setup: dict[str, object], role: str) -> None:
    first = rules_hash(_resolve(setup, role))
    project_rule(setup, "core/writing.extra.md", "No em dashes")
    setup["hashes"] = (first, rules_hash(_resolve(setup, role)))


def _rules(setup: dict[str, object]) -> dict[str, Rule]:
    rules = setup["rules"]
    assert isinstance(rules, list)
    return {rule.name: rule for rule in rules}  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]


@then(parsers.parse("the rules are {names} in that order"))
def rule_order(setup: dict[str, object], names: str) -> None:
    assert list(_rules(setup)) == _quoted(names)


@then(parsers.parse('every rule comes from "{source}"'))
def every_source(setup: dict[str, object], source: str) -> None:
    assert {rule.source for rule in _rules(setup).values()} == {source}


@then(parsers.parse('the rule "{name}" comes from "{source}"'))
def rule_source(setup: dict[str, object], name: str, source: str) -> None:
    assert _rules(setup)[name].source == source


@then(parsers.parse('the text of "{name}" is "{text}"'))
def rule_text(setup: dict[str, object], name: str, text: str) -> None:
    assert _rules(setup)[name].text.strip() == text


@then(parsers.parse('the text of "{name}" ends with "{text}"'))
def rule_text_end(setup: dict[str, object], name: str, text: str) -> None:
    rule = _rules(setup)[name]
    assert rule.text.strip().endswith(text)
    assert rule.text.startswith(f"Generic {name}")


@then(parsers.parse('resolving fails with a message mentioning "{text}"'))
def fails(setup: dict[str, object], text: str) -> None:
    assert "rules" not in setup
    assert text in str(setup["error"])


@then(parsers.parse('the output has the heading "{heading}"'))
def heading(setup: dict[str, object], heading: str) -> None:
    assert f"## {heading}" in str(setup["output"]).splitlines()


@then(parsers.parse('the output has the line "{line}"'))
def has_line(setup: dict[str, object], line: str) -> None:
    assert line in str(setup["output"]).splitlines()


@then("the two hashes differ")
def hashes_differ(setup: dict[str, object]) -> None:
    first, second = setup["hashes"]  # pyright: ignore[reportGeneralTypeIssues]
    assert first != second


@then("the two hashes are equal")
def hashes_equal(setup: dict[str, object]) -> None:
    first, second = setup["hashes"]  # pyright: ignore[reportGeneralTypeIssues]
    assert first == second


@then(parsers.parse('the rule "{name}" is not included'))
def not_included(setup: dict[str, object], name: str) -> None:
    assert name not in _rules(setup)


@given("the generic rules folder does not exist")
def no_generic(setup: dict[str, object], tmp_path: Path) -> None:
    setup["generic"] = tmp_path / "missing"
