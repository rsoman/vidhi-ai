"""Step definitions for features/approvers.feature (spec 001 AC13, AC14, AC15).

The functions under test live in vidhi.services.run_step and are looked up when a step runs, not
when this module is imported, so a missing function fails each scenario on its own instead of
failing the whole module at collection.
"""

import pytest
from pytest_bdd import given, parsers, scenarios, then

from vidhi.core.project import Project
from vidhi.services import run_step as step

scenarios("approvers.feature")


def _names(text: str) -> frozenset[str]:
    """The logins in a step's comma-separated text, as a set (order does not matter)."""
    return frozenset(name.strip() for name in text.split(","))


@given(parsers.parse('the owner variable holds "{value}"'))
def owner_variable_holds(project: Project, monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    """Set the variable the project's settings name for the owner to the given text."""
    monkeypatch.setenv(project.owner_variable, value)


@given("the owner variable is not set")
def owner_variable_not_set(project: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove the owner variable, as on a machine where nobody set it."""
    monkeypatch.delenv(project.owner_variable, raising=False)


@given("no agent App slug is set")
def no_agent_slug(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove VIDHI_AGENT_SLUG, so the trusted accounts hold no agent App login."""
    monkeypatch.delenv("VIDHI_AGENT_SLUG", raising=False)


@then(parsers.parse('the approvers are "{names}"'))
def approvers_are(project: Project, names: str) -> None:
    """approvers(project) returns exactly the given logins, as a frozenset."""
    assert step.approvers(project) == _names(names)


@then("there are no approvers")
def no_approvers(project: Project) -> None:
    """approvers(project) returns an empty frozenset, so no gate can pass (AC14)."""
    assert step.approvers(project) == frozenset()


@then(parsers.parse('reading the approvers fails, naming "{variable}" and "{login}"'))
def approvers_refused(project: Project, variable: str, login: str) -> None:
    """approvers(project) raises ValueError whose message names the variable and the bad login,
    so the owner knows what to fix."""
    with pytest.raises(ValueError) as error:
        step.approvers(project)
    assert variable in str(error.value)
    assert login in str(error.value)


@then(parsers.parse('the trusted accounts are "{names}"'))
def trusted_are(project: Project, names: str) -> None:
    """trusted_accounts(project) holds GitHub Actions and every approver, nothing else."""
    assert step.trusted_accounts(project) == _names(names)
