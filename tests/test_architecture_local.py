"""Starting an architecture review from the owner's own computer (spec 014)."""

import sys
from pathlib import Path

import pytest

from vidhi.cli import architecture_review as command
from vidhi.cli.claude_run import claude_run_from_environment
from vidhi.core.outcome import Outcome


class Viewer:
    """The owner's own GitHub client: only the login its token belongs to."""

    def viewer_login(self) -> str:
        return "owner"


@pytest.fixture
def local(example_repo: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """A local session: no Actions variables, the owner's token, an App key that mints a token."""
    monkeypatch.chdir(example_repo)
    for name in ("GITHUB_ACTIONS", "GITHUB_ACTOR", "GITHUB_TRIGGERING_ACTOR", "GITHUB_REF_NAME"):
        monkeypatch.delenv(name, raising=False)
    for name in ("GH_TOKEN", "VIDHI_AGENT_TOKEN", "VIDHI_AGENT_SLUG", "GITHUB_REPOSITORY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HARNESS_OWNER", "owner")
    seen: dict[str, object] = {}
    monkeypatch.setattr(command, "client_for", lambda project: Viewer())
    monkeypatch.setattr(
        command,
        "with_agent_token",
        lambda source, project: {
            **source,
            "VIDHI_AGENT_TOKEN": "minted",
            "VIDHI_AGENT_SLUG": "acme-team",
        },
    )
    monkeypatch.setattr(command, "check_project", lambda *a, **k: [])

    def fake_start(
        context: object, run: object, *, actor: str, repo: Path, on_created: object
    ) -> Outcome:
        seen.update(actor=actor, run=run, posted_with=getattr(context.github, "_token", ""))  # type: ignore[attr-defined]
        return Outcome()

    monkeypatch.setattr(command, "start_review", fake_start)
    monkeypatch.setattr(sys, "argv", ["harness-architecture-review", "start"])
    return seen


@pytest.mark.spec014_AC1
def test_a_local_start_acts_as_the_owner_and_posts_as_the_agent(local: dict[str, object]) -> None:
    with pytest.raises(SystemExit) as stop:
        command.main()
    assert stop.value.code == 0
    assert local["actor"] == "owner"
    assert local["posted_with"] == "minted"


@pytest.mark.spec014_AC1
def test_a_local_start_by_someone_else_is_still_refused_by_the_service(
    local: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        command,
        "client_for",
        lambda project: type("V", (), {"viewer_login": lambda s: "stranger"})(),
    )
    with pytest.raises(SystemExit):
        command.main()
    assert local["actor"] == "stranger"


def test_a_local_run_is_recorded_as_local_and_loads_the_installed_plugin(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    run = claude_run_from_environment(example_repo)
    assert run.place.ran_on == "local"
    assert run.plugin_dir is None


def test_a_local_run_loads_the_plugin_from_the_folder_the_owner_names(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("VIDHI_PLUGIN_DIR", "checkout")
    assert claude_run_from_environment(example_repo).plugin_dir == Path("checkout")


def test_a_run_on_github_is_recorded_as_github(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert claude_run_from_environment(example_repo).place.ran_on == "github"
