"""The pipeline's GitHub adapter and command, against a mock GitHub (spec 011)."""

import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

from vidhi.adapters.github_files import CLOSES
from vidhi.adapters.github_pipeline import PipelineClient
from vidhi.cli import pipeline as command

from .conftest import write_settings

ISSUES = [
    {"number": 1, "labels": [{"name": "ai:queued"}], "state": "open"},
    {"number": 2, "labels": [{"name": "ai:queued"}], "state": "open", "pull_request": {}},
]


class Server:
    """Answers the few GitHub requests these tests make, and keeps what was posted."""

    def __init__(self) -> None:
        self.posted: list[tuple[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/repos/acme/example")
        if request.method != "GET":
            self.posted.append((path, json.loads(request.content or b"null")))
            return httpx.Response(204 if "dispatches" in path else 200, json=None)
        answers: dict[str, Any] = {
            "/issues": ISSUES,
            "/issues/1": ISSUES[0],
            "/pulls": [{"number": 3, "body": "Closes #1"}, {"number": 4, "body": "see #1"}],
            "/issues/3": {"body": "Fixes: #1", "pull_request": {}},
            "/pulls/3": {
                "body": "Fixes: #1",
                "head": {"sha": "a", "ref": "b"},
                "base": {"sha": "c"},
            },
            "/pulls/3/files": [{"filename": "src/a.py"}],
        }
        return httpx.Response(200, json=answers.get(path, []))


def client(server: Server) -> PipelineClient:
    return PipelineClient(
        token="t", repository="acme/example", transport=httpx.MockTransport(server)
    )


@pytest.mark.spec011_AC7
def test_labeled_issues_leaves_pull_requests_out() -> None:
    assert [i.number for i in client(Server()).labeled_issues("ai:queued")] == [1]


@pytest.mark.spec011_AC2
def test_a_pr_is_linked_by_the_words_that_close_its_issue() -> None:
    github = client(Server())
    assert [(p.number, p.head_ref) for p in github.pulls_closing(1)] == [(3, "b")]
    assert github.issue_closed_by(3) == 1
    assert github.changed_files(3) == ["src/a.py"]


@pytest.mark.spec011_AC5
def test_dispatch_sends_the_ref_and_inputs() -> None:
    server = Server()
    client(server).dispatch("vidhi-pipeline.yml", ref="main", inputs={"feature": "1"})
    path, body = server.posted[0]
    assert path == "/actions/workflows/vidhi-pipeline.yml/dispatches"
    assert body == {"ref": "main", "inputs": {"feature": "1"}}


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Server:
    """A project folder and a workflow environment, with the mock GitHub behind the command."""
    write_settings(tmp_path)
    monkeypatch.chdir(tmp_path)
    server = Server()
    monkeypatch.setattr(
        command,
        "PipelineClient",
        lambda *, token, repository: client(server),
    )
    for name, value in {
        "GH_TOKEN": "t",
        "GITHUB_REPOSITORY": "acme/example",
        "HARNESS_OWNER": "owner",
        "VIDHI_PIPELINE": "on",
        "GITHUB_OUTPUT": str(tmp_path / "out"),
    }.items():
        monkeypatch.setenv(name, value)
    return server


def run(monkeypatch: pytest.MonkeyPatch, *args: str) -> int:
    monkeypatch.setattr(sys, "argv", ["harness-pipeline", *args])
    with pytest.raises(SystemExit) as stop:
        command.main()
    return int(stop.value.code or 0)


@pytest.mark.spec011_AC1
def test_claim_hands_the_step_to_the_workflow(
    project: Server, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ISSUE_ONLY = [{"number": 1, "labels": [{"name": "ai:queued"}], "state": "open"}]

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("labels") == "ai:queued":
            return httpx.Response(200, json=ISSUE_ONLY)
        if request.method == "GET" and request.url.path.endswith("/issues/1/comments"):
            marker = "<!-- harness-pipeline v1 project=example state=queued -->"
            return httpx.Response(200, json=[{"id": 5, "body": marker, "user": {"login": "owner"}}])
        if request.url.path.endswith("/issues/1/events"):
            ready = {"event": "labeled", "label": {"name": "ready"}, "actor": {"login": "owner"}}
            return httpx.Response(200, json=[ready])
        if request.method == "GET" and request.url.path.endswith("/issues/1"):
            return httpx.Response(200, json=ISSUE_ONLY[0])
        if request.method == "GET":
            return httpx.Response(200, json=[])
        return httpx.Response(200, json={"id": 9})

    monkeypatch.setattr(
        command,
        "PipelineClient",
        lambda *, token, repository: PipelineClient(
            token="t", repository="acme/example", transport=httpx.MockTransport(answer)
        ),
    )
    assert run(monkeypatch, "claim") == 0
    assert (tmp_path / "out").read_text().splitlines() == [
        "claimed=1",
        "feature=1",
        "pr=0",
        "step=spec",
        "ref=",
    ]


@pytest.mark.spec011_AC4
def test_accept_ignores_an_event_that_starts_nothing(
    project: Server, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"action": "opened"}))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "issues")
    assert run(monkeypatch, "accept") == 0
    assert project.posted == []


@pytest.mark.spec011_AC2
def test_only_a_closing_line_links_a_pr() -> None:
    assert CLOSES.findall("Intro\nCloses #1") == ["1"]
    assert CLOSES.findall("This does not fix #1") == []
