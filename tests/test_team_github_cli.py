"""The harness-github command line, and the calls it makes to GitHub."""

import io
import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

from tests.fakes import BOT, FakeGitHub
from tests.test_team_github import Pulls
from vidhi.adapters.github_pipeline import PipelineClient
from vidhi.cli import github as cli
from vidhi.core.github import Comment

SETTINGS = """
[project]
id = "shop"
repository = "acme/shop"
owner_variable = "HARNESS_OWNER"
model = "sonnet"

[paths]

[roles]
"""


class Shop(Pulls):
    """A fake GitHub for the command line."""


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project folder to run the command in."""
    (tmp_path / ".harness").mkdir()
    (tmp_path / ".harness" / "project.toml").write_text(SETTINGS)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    monkeypatch.delenv("VIDHI_AGENT_SLUG", raising=False)
    return tmp_path


def _call(monkeypatch: pytest.MonkeyPatch, github: FakeGitHub, *words: str, text: str = "") -> int:
    """Run the command with a fake GitHub and give its exit code."""
    monkeypatch.setattr(cli, "team_client", lambda project: github)
    monkeypatch.setattr(sys, "argv", ["harness-github", *words])
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))
    with pytest.raises(SystemExit) as ended:
        cli.main()
    return int(str(ended.value.code))


def test_the_commands_reach_github(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Comment, label and unlabel do what their words say."""
    github = Shop(labels=[])

    assert _call(monkeypatch, github, "comment", "7", text="hello") == 0
    assert _call(monkeypatch, github, "label", "7", "bug") == 0
    assert github.labels == ["bug"]
    assert _call(monkeypatch, github, "label", "7", "bug", "--remove") == 0
    assert github.labels == []
    assert github.stored[-1].body == "hello"
    assert "#7" in capsys.readouterr().out


def test_an_edit_uses_the_agent_apps_login(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """With the App's name set, its bot's comments can be changed."""
    monkeypatch.setenv("VIDHI_AGENT_SLUG", "vidhi-agent")
    github = Shop(stored=[Comment(id=4, body="old", author="vidhi-agent[bot]")], viewer=BOT)

    assert _call(monkeypatch, github, "edit-comment", "4", text="new") == 0
    assert github.stored[0].body == "new"


def test_a_refusal_ends_with_a_failure(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team sees why, and that it did not work."""
    assert _call(monkeypatch, Shop(), "read", "actions/secrets") == 1
    assert "Not readable" in capsys.readouterr().err


def test_the_repository_is_the_runs_own(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """On GitHub, settings that name another repository are not followed."""
    monkeypatch.setenv("GITHUB_REPOSITORY", "acme/other")
    github = Shop()

    assert _call(monkeypatch, github, "comment", "7", text="hello") == 1
    assert github.stored == []
    assert "acme/other" in capsys.readouterr().err


def _client(seen: list[httpx.Request], answer: httpx.Response) -> PipelineClient:
    """A real client whose requests are noted and answered."""

    def handle(request: httpx.Request) -> httpx.Response:
        """Note the request."""
        seen.append(request)
        return answer

    return PipelineClient(
        token="made-up-token", repository="acme/shop", transport=httpx.MockTransport(handle)
    )


def _sent(request: httpx.Request) -> dict[str, Any]:
    """The body of a request."""
    return json.loads(request.content)


def test_a_pull_request_is_opened_as_a_draft_with_secrets_hidden() -> None:
    """The title and the text are masked like every post."""
    seen: list[httpx.Request] = []
    client = _client(seen, httpx.Response(201, json={"number": 12}))

    assert client.create_pull("made-up-token", "made-up-token", "spec-1", "main") == 12
    sent = _sent(seen[0])
    assert (seen[0].method, seen[0].url.path) == ("POST", "/repos/acme/shop/pulls")
    assert (sent["head"], sent["base"], sent["draft"]) == ("spec-1", "main", True)
    assert "made-up-token" not in sent["title"] + sent["body"]


def test_a_description_is_changed_with_secrets_hidden() -> None:
    """Only the text of the pull request changes."""
    seen: list[httpx.Request] = []
    _client(seen, httpx.Response(200, json={})).edit_pull(7, "made-up-token")

    assert (seen[0].method, seen[0].url.path) == ("PATCH", "/repos/acme/shop/pulls/7")
    assert list(_sent(seen[0])) == ["body"]
    assert "made-up-token" not in _sent(seen[0])["body"]


def test_changes_are_asked_for_as_text() -> None:
    """The diff comes back as written."""
    seen: list[httpx.Request] = []
    client = _client(seen, httpx.Response(200, text="+line"))

    assert client.diff("/repos/acme/shop/pulls/7") == "+line"
    assert seen[0].headers["accept"] == "application/vnd.github.diff"


def test_an_inline_comment_is_put_on_the_latest_commit() -> None:
    """The comment points at the line of the pull request's head."""
    seen: list[httpx.Request] = []
    head = {"head": {"sha": "abc"}, "base": {"sha": "def"}}
    client = _client(seen, httpx.Response(200, json=head))

    client.create_review_comment(7, "src/a.py", 3, "made-up-token")

    assert seen[-1].url.path == "/repos/acme/shop/pulls/7/comments"
    sent = _sent(seen[-1])
    assert (sent["commit_id"], sent["path"], sent["line"], sent["side"]) == (
        "abc",
        "src/a.py",
        3,
        "RIGHT",
    )
    assert "made-up-token" not in sent["body"]


def test_the_default_branch_is_asked_of_github() -> None:
    """The repository says which branch it is."""
    seen: list[httpx.Request] = []
    client = _client(seen, httpx.Response(200, json={"default_branch": "trunk"}))

    assert client.default_branch() == "trunk"
    assert seen[0].url.path == "/repos/acme/shop"
