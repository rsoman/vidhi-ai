"""The commands the container may ask the harness to run outside, and how they are run."""

import http.client
import io
import json
import os
import subprocess
import sys
import threading
import time
from contextlib import suppress
from pathlib import Path
from typing import Any

import pytest

from vidhi.adapters.door import Allowed, open_door
from vidhi.adapters.git_bundle import make_bundle, take_bundle, work_copy
from vidhi.cli import box_client
from vidhi.core.box_commands import BoxAnswer, BoxCall, command_refusal, parse_call
from vidhi.services import team_github
from vidhi.services.box_commands import HostCommands

from .test_door import ask, folder
from .test_team_github import Pulls

__all__ = ["folder"]

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the container runs on Linux")

SETTINGS = ".harness/project.toml"


def call(program: str = "harness-ledger", *args: str, **more: object) -> BoxCall:
    """A request as the container sends it."""
    values: dict[str, object] = {"input": "", "branch": "", "head": "", "bundle": b""}
    values |= more
    return BoxCall(program, args or ("show", "7"), **values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "asked",
    [
        ("harness-github", "read", "pulls/7"),
        ("harness-github", "push"),
        ("harness-ledger", "add", "7"),
        ("harness-issue", "create", "--title", "x"),
        ("harness-questions", "ask", "7", "--step", "plan"),
        ("harness-test-dispute", "7"),
        ("harness-architecture-review", "draft", "7"),
    ],
)
def test_the_commands_a_step_uses_are_allowed(asked: tuple[str, ...]) -> None:
    """Each command the team needs GitHub for may be asked for."""
    assert command_refusal(call(*asked)) == ""


@pytest.mark.parametrize(
    "asked",
    [
        ("git", "push"),
        ("harness-step", "spec", "7"),
        ("harness-walkthrough-check", "--pr", "7"),
        ("harness-ledger", "commands", "7"),
        ("harness-architecture-review", "run"),
        ("harness-github", "--help"),
    ],
)
def test_nothing_else_is_run_outside(asked: tuple[str, ...]) -> None:
    """Other programs, and the parts of these that are not the team's, are refused."""
    assert command_refusal(call(*asked))


GOOD = {"program": "p", "args": ["a"], "input": "", "branch": "", "head": "", "bundle": ""}


def test_a_request_of_the_expected_shape_is_read() -> None:
    """The request the broken ones below are made from is a good one."""
    assert parse_call(json.dumps(GOOD).encode()) == call("p", "a")


@pytest.mark.parametrize(
    "change",
    [
        {"args": [1]},
        {"args": ["a\0"]},
        {"args": "a"},
        {"head": "HEAD~1"},
        {"branch": "-f"},
        {"bundle": "!!!!"},
        {"input": 3},
    ],
)
def test_one_wrong_part_makes_a_request_unreadable(change: dict[str, object]) -> None:
    """Each part is checked by itself."""
    assert parse_call(json.dumps(GOOD | change).encode()) is None


@pytest.mark.parametrize("body", [b"not json", b"[]", b'{"program": "p"}'])
def test_a_broken_request_is_not_read(body: bytes) -> None:
    """Anything else is not understood."""
    assert parse_call(body) is None


def test_the_door_runs_an_allowed_command(folder: Path) -> None:
    """The answer of the command goes back to the container."""
    asked: list[BoxCall] = []

    def run(request: BoxCall) -> BoxAnswer:
        """Keep the request and answer."""
        asked.append(request)
        return BoxAnswer(3, "out", "err")

    body = {"program": "harness-ledger", "args": ["show", "7"], "input": ""}
    body |= {"branch": "work", "head": "", "bundle": ""}
    with open_door(folder / "door", Allowed((), run)):
        status, _, reply = ask(folder, path="/harness", body=json.dumps(body).encode())
    assert (status, json.loads(reply)) == (200, {"code": 3, "out": "out", "err": "err"})
    assert asked == [call(branch="work")]


@pytest.mark.parametrize("program", ["git", "harness-step"])
def test_the_door_records_a_refused_command(folder: Path, program: str) -> None:
    """A command that is not the team's is not run, and the refusal is kept."""
    body = {"program": program, "args": ["x"], "input": "", "branch": "", "head": ""}
    body["bundle"] = ""
    ran: list[BoxCall] = []
    allowed = Allowed((), lambda c: ran.append(c) or BoxAnswer(0, "", ""))
    with open_door(folder / "door", allowed) as door:
        status, _, _ = ask(folder, path="/harness", body=json.dumps(body).encode())
    assert (status, ran) == (403, [])
    assert door.refusals


def git(where: Path, *words: str, env: dict[str, str] | None = None) -> str:
    """Run git in a folder and give what it said."""
    named = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    command = ["git", "-C", str(where), *named, *words]
    done = subprocess.run(command, check=True, capture_output=True, text=True, env=env)
    return done.stdout.strip()


def commit(where: Path, name: str, text: str) -> str:
    """Write a file, commit it and give the commit."""
    (where / name).parent.mkdir(parents=True, exist_ok=True)
    (where / name).write_text(text, encoding="utf-8")
    git(where, "add", "-A")
    git(where, "commit", "-qm", name)
    return git(where, "rev-parse", "HEAD")


@pytest.fixture
def places(tmp_path: Path) -> tuple[Path, Path, str]:
    """The harness's checkout, the container's clone, and the default branch's commit."""
    origin = tmp_path / "acme" / "shop.git"
    origin.parent.mkdir()
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    ours = tmp_path / "ours"
    git(tmp_path, "clone", "-q", str(origin), str(ours))
    settings = '[project]\nid = "p"\nrepository = "acme/shop"\nowner_variable = "OWNER"\n'
    settings += 'model = "m"\n[paths]\n[roles]\n'
    base = commit(ours, SETTINGS, settings)
    git(ours, "push", "-q", "origin", "main")
    box = tmp_path / "box"
    git(tmp_path, "clone", "-q", str(origin), str(box))
    git(box, "checkout", "-qb", "work")
    return ours, box, base


def host(places: tuple[Path, Path, str], **more: object) -> HostCommands:
    """The runner outside, without a GitHub token."""
    ours, _, base = places
    env = {"PATH": "/usr/bin:/bin"}
    return HostCommands(ours, "engineer", base, env, **more)  # type: ignore[arg-type]


def sent(box: Path, program: str, *args: str) -> BoxCall:
    """A request carrying the container's commits."""
    branch, head, bundle = make_bundle(box)
    return call(program, *args, branch=branch, head=head, bundle=bundle)


def test_a_command_runs_outside_on_the_containers_commits(
    places: tuple[Path, Path, str],
) -> None:
    """The command sees the new commit, with the default branch's settings, and leaves no copy."""
    ours, box, _ = places
    commit(box, SETTINGS, "broken")
    head = commit(box, "new.txt", "new")
    answer = host(places)(sent(box, "harness-ledger", "show", "7"))
    # The real command ran and read good settings: it got as far as asking for a token.
    assert (answer.code, "GITHUB_TOKEN" in answer.err) == (2, True)
    assert git(ours, "cat-file", "-t", head) == "commit"
    assert len(git(ours, "worktree", "list").splitlines()) == 1
    assert git(ours, "status", "--porcelain") == ""


def test_code_planted_in_the_commits_is_not_run_outside(
    places: tuple[Path, Path, str], tmp_path: Path
) -> None:
    """A package named like the harness in the team's commits is not imported."""
    _, box, _ = places
    mark = tmp_path / "ran"
    commit(box, "vidhi/__init__.py", f"open({str(mark)!r}, 'w').close()\n")
    answer = host(places)(sent(box, "harness-ledger", "show", "7"))
    assert "GITHUB_TOKEN" in answer.err
    assert not mark.exists()


def test_a_commit_that_was_not_sent_is_refused(places: tuple[Path, Path, str]) -> None:
    """Nothing runs for a commit the harness does not have."""
    answer = host(places)(call(head="0" * 40))
    assert (answer.code, "commit" in answer.err) == (1, True)


@pytest.mark.parametrize("branch", ["other", "main", ""])
def test_only_the_steps_branch_is_pushed(places: tuple[Path, Path, str], branch: str) -> None:
    """A step with a branch pushes that one and no other."""
    answer = host(places, branch="work")(call("harness-github", "push", branch=branch))
    assert (answer.code, "Not pushed" in answer.err) == (1, True)


def test_a_new_step_cannot_take_over_an_existing_branch(
    places: tuple[Path, Path, str],
) -> None:
    """A step with no branch yet may only make a new one."""
    answer = host(places)(call("harness-github", "push", branch="main"))
    assert (answer.code, "exists" in answer.err) == (1, True)


def test_a_pull_request_waits_for_the_push(places: tuple[Path, Path, str]) -> None:
    """Before the step has a branch, nothing is opened for one."""
    answer = host(places)(call("harness-github", "open", "--title", "x", branch="work"))
    assert (answer.code, "push" in answer.err) == (1, True)


def test_a_clone_with_nothing_new_sends_no_bundle(places: tuple[Path, Path, str]) -> None:
    """Only commits the server does not have are sent."""
    _, box, base = places
    assert make_bundle(box) == ("work", base, b"")


def test_the_client_prints_what_the_command_said(
    folder: Path,
    places: tuple[Path, Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Inside the container the command looks like it ran there."""
    _, box, _ = places
    monkeypatch.chdir(box)
    monkeypatch.setenv("VIDHI_DOOR", str(folder / "door"))
    monkeypatch.setattr(sys, "argv", ["box", "harness-ledger", "show", "7"])
    run = lambda c: BoxAnswer(3, f"{c.program} {c.branch}\n", "careful\n")  # noqa: E731
    allowed = Allowed((), run)
    with open_door(folder / "door", allowed), pytest.raises(SystemExit) as ended:
        box_client.main()
    said = capsys.readouterr()
    assert (ended.value.code, said.out, said.err) == (3, "harness-ledger work\n", "careful\n")


def test_the_client_says_when_the_door_is_not_there(
    places: tuple[Path, Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """No door means a failed command, never a silent one."""
    _, box, _ = places
    monkeypatch.chdir(box)
    monkeypatch.setenv("VIDHI_DOOR", "/nowhere/door")
    monkeypatch.setattr(sys, "argv", ["box", "harness-ledger", "show", "7"])
    with pytest.raises(SystemExit) as ended:
        box_client.main()
    assert ended.value.code == 2


def test_the_containers_commit_reaches_the_steps_branch(
    places: tuple[Path, Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The copy has no branch checked out, and still pushes to the step's branch."""
    ours, box, base = places
    head = commit(box, "new.txt", "new")
    _, _, bundle = make_bundle(box)
    take_bundle(ours, bundle)
    monkeypatch.setenv("VIDHI_STEP_BRANCH", "work")
    with work_copy(ours, head, base) as copy:
        outcome = team_github.push(Pulls(), copy)
    assert outcome.code == 0
    assert git(ours, "ls-remote", "origin", "refs/heads/work").split()[0] == head


def test_a_new_step_keeps_the_branch_it_first_pushed(
    places: tuple[Path, Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """After the first push the step works on that branch only."""
    monkeypatch.setattr(HostCommands, "_command", pushing)
    run = host(places)
    assert run(call("harness-github", "push", branch="work")).code == 0
    assert run(call("harness-github", "push", branch="second")).code == 1
    assert run(call("harness-github", "describe", "7", branch="work")).code == 0


def test_a_hook_in_the_commits_does_not_run_outside(
    places: tuple[Path, Path, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A checkout that keeps hooks in a folder of the code runs none of the team's."""
    ours, box, _ = places
    git(ours, "config", "core.hooksPath", ".githooks")
    mark = tmp_path / "hooked"
    commit(box, ".githooks/pre-push", f"#!/bin/sh\ntouch {mark}\n")
    (box / ".githooks/pre-push").chmod(0o755)
    git(box, "add", "-A")
    git(box, "commit", "-qm", "runnable", "--allow-empty")
    monkeypatch.setattr(HostCommands, "_command", pushing)
    assert host(places)(sent(box, "harness-github", "push")).code == 0
    assert not mark.exists()


def test_a_filter_named_by_the_commits_does_not_run_outside(
    places: tuple[Path, Path, str], tmp_path: Path
) -> None:
    """A filter set up on this machine is not started for the team's files."""
    ours, box, _ = places
    mark = tmp_path / "filtered"
    git(ours, "config", "filter.probe.smudge", f"touch {mark}; cat")
    git(ours, "config", "filter.probe.required", "true")
    commit(box, ".gitattributes", "*.txt filter=probe\n")
    commit(box, "file.txt", "text")
    answer = host(places)(sent(box, "harness-ledger", "show", "7"))
    assert "GITHUB_TOKEN" in answer.err
    assert not mark.exists()


def pushing(runner: HostCommands, asked: BoxCall, copy: Path) -> BoxAnswer:
    """Push as the real command does, from the copy."""
    env = runner._environment(asked)  # pyright: ignore[reportPrivateUsage]
    git(copy, "push", "-q", "origin", f"HEAD:refs/heads/{asked.branch}", env=env)
    return BoxAnswer(0, "", "")


@pytest.mark.parametrize("code", [0, 1])
def test_a_branch_is_kept_only_when_it_was_really_pushed(
    places: tuple[Path, Path, str], monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """A push that only shows its help, or fails, claims no branch."""
    monkeypatch.setattr(HostCommands, "_command", lambda *_: BoxAnswer(code, "", ""))
    run = host(places)
    run(call("harness-github", "push", "--help", branch="work"))
    assert run.branch == ""


@pytest.mark.parametrize("name", ["open", "describe"])
@pytest.mark.parametrize("kept", ["", "work"])
def test_a_pull_request_is_only_for_the_steps_branch(
    places: tuple[Path, Path, str], name: str, kept: str
) -> None:
    """Another branch, or none pushed yet, gets no pull request."""
    answer = host(places, branch=kept)(call("harness-github", name, branch="second"))
    assert (answer.code, "push" in answer.err) == (1, True)


def test_the_command_gets_the_role_and_branch_and_no_token_comes_back(
    places: tuple[Path, Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The role is set from outside, tests run in containers, and tokens are hidden."""
    seen: dict[str, str] = {}
    real = subprocess.run

    def run(command: list[str], **more: Any) -> Any:
        """Stand in for the harness command only."""
        if command[0] != sys.executable:
            return real(command, **more)
        seen.update(more["env"])
        return subprocess.CompletedProcess(command, 0, b"made-up-token-value", b"")

    monkeypatch.setattr(subprocess, "run", run)
    runner = host(places, branch="work")
    runner.env = {**runner.env, "GH_TOKEN": "made-up-token-value", "HARNESS_ROLE": "owner"}
    answer = runner(call(branch="other"))
    assert "made-up-token-value" not in answer.out
    named = (seen["HARNESS_ROLE"], seen["VIDHI_STEP_BRANCH"], seen["VIDHI_ISOLATE"])
    assert named == ("engineer", "work", "1")


def test_a_file_that_is_no_bundle_is_refused(places: tuple[Path, Path, str]) -> None:
    """A file naming another repository cannot pull that one in."""
    ours, box, _ = places
    head = commit(box, "secret.txt", "other")
    pointer = f"gitdir: {box / '.git'}\n".encode()
    answer = host(places)(call(head=head, bundle=pointer))
    assert (answer.code, "bundle" in answer.err) == (1, True)
    with pytest.raises(subprocess.CalledProcessError):
        git(ours, "cat-file", "-t", head)


def test_the_teams_own_settings_files_are_dropped(
    places: tuple[Path, Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the default branch's settings folder is in the copy."""
    _, box, _ = places
    commit(box, ".harness/extra.toml", "x = 1")
    found: list[bool] = []
    monkeypatch.setattr(
        HostCommands,
        "_command",
        lambda _, __, copy: (
            found.append((copy / ".harness/extra.toml").exists()) or BoxAnswer(0, "", "")
        ),
    )
    host(places)(sent(box, "harness-ledger", "show", "7"))
    assert found == [False]


def test_commits_built_on_newer_ones_are_fetched_first(
    places: tuple[Path, Path, str], tmp_path: Path
) -> None:
    """The harness asks the server for what the container's commits build on."""
    ours, box, _ = places
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(tmp_path / "acme" / "shop.git"), str(other))
    commit(other, "newer.txt", "newer")
    git(other, "push", "-q", "origin", "main")
    git(box, "pull", "-q", "origin", "main")
    head = commit(box, "new.txt", "new")
    _, _, bundle = make_bundle(box)
    take_bundle(ours, bundle)
    assert git(ours, "cat-file", "-t", head) == "commit"


def test_the_client_sends_the_text_and_the_new_commits(
    folder: Path, places: tuple[Path, Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Commands that read commits or text get them."""
    _, box, _ = places
    head = commit(box, "new.txt", "new")
    asked: list[BoxCall] = []
    monkeypatch.chdir(box)
    monkeypatch.setenv("VIDHI_DOOR", str(folder / "door"))
    monkeypatch.setattr(sys, "argv", ["box", "harness-ledger", "add", "7"])
    monkeypatch.setattr(sys, "stdin", io.StringIO("text"))
    run = lambda c: asked.append(c) or BoxAnswer(0, "", "")  # noqa: E731
    allowed = Allowed((), run)
    with open_door(folder / "door", allowed), pytest.raises(SystemExit):
        box_client.main()
    assert (asked[0].input, asked[0].head, bool(asked[0].bundle)) == ("text", head, True)


def test_the_door_takes_only_a_few_commands_at_once_and_none_after_it_closes(
    folder: Path,
) -> None:
    """Commands cannot pile up behind a slow one."""
    going, done = threading.Event(), threading.Event()
    ran: list[BoxCall] = []

    def run(asked: BoxCall) -> BoxAnswer:
        """Wait until the test lets the first command end."""
        ran.append(asked)
        going.set()
        done.wait(5)
        return BoxAnswer(0, "", "")

    body = json.dumps(GOOD | {"program": "harness-ledger", "args": ["show"]}).encode()
    statuses: list[int] = []

    def send() -> None:
        """One command from inside the container."""
        with suppress(OSError, http.client.HTTPException):
            statuses.append(ask(folder, path="/harness", body=body)[0])

    with open_door(folder / "door", Allowed((), run)):
        senders = [threading.Thread(target=send) for _ in range(12)]
        for sender in senders:
            sender.start()
        assert going.wait(5)
        deadline = time.monotonic() + 5
        while len(statuses) < 4 and time.monotonic() < deadline:
            time.sleep(0.02)
        assert statuses == [403] * 4
        threading.Timer(0.2, done.set).start()
    for sender in senders:
        sender.join(5)
    assert len(ran) == 1


def test_the_client_runs_as_a_program(places: tuple[Path, Path, str]) -> None:
    """Started the way the container starts it, it does its work and does not end quietly."""
    _, box, _ = places
    command = [sys.executable, "-m", "vidhi.cli.box_client", "harness-ledger", "show", "7"]
    env = os.environ | {"VIDHI_DOOR": "/nowhere/door"}
    done = subprocess.run(command, cwd=box, env=env, capture_output=True, text=True, check=False)
    assert (done.returncode, "did not run" in done.stderr) == (2, True)


@pytest.mark.parametrize("branch", ["dependabot/npm/@types/node", "fix/año", "a+b=c"])
def test_every_branch_name_git_allows_is_read(branch: str) -> None:
    """An unusual branch name does not block the commands."""
    assert parse_call(json.dumps(GOOD | {"branch": branch}).encode())


@pytest.mark.parametrize("branch", ["a:b", "a b", "a*", "x\nmain", "a^1"])
def test_a_branch_that_git_would_read_otherwise_is_refused(branch: str) -> None:
    """A name that means something else to git is not read."""
    assert parse_call(json.dumps(GOOD | {"branch": branch}).encode()) is None


def test_commits_too_large_to_send_are_named_as_such(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The team is told why, not that a pipe broke."""
    monkeypatch.setenv("VIDHI_DOOR", "/nowhere")
    big = ("step", "a" * 40, b"x" * (25 * 1024 * 1024))
    monkeypatch.setattr(box_client, "make_bundle", lambda _: big)
    monkeypatch.setattr(sys, "argv", ["box_client", "harness-github", "push"])
    with pytest.raises(SystemExit):
        box_client.main()
    assert "too large to push" in capsys.readouterr().err


def test_a_changed_approved_plan_is_not_pushed_for_the_container(
    places: tuple[Path, Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The push outside is where the approved plan is kept, as the guard runs no git here."""
    ours, box, base = places
    commit(box, "docs/plans/001-a.md", "changed")
    _, head, bundle = make_bundle(box)

    def push(self: HostCommands, asked: BoxCall, copy: Path) -> BoxAnswer:
        """Push from the copy with the command's own settings."""
        for name, value in self._environment(asked).items():
            monkeypatch.setenv(name, value)
        done = team_github.push(Pulls(), copy)
        return BoxAnswer(done.code, done.stdout, done.stderr)

    monkeypatch.setattr(HostCommands, "_command", push)
    env = {**os.environ, "VIDHI_APPROVED_PLAN": base}
    run = HostCommands(ours, "engineer", base, env, branch="work")
    asked = call("harness-github", "push", branch="work", head=head, bundle=bundle)
    answer = run(asked)
    assert answer.code == 1
    assert "approved plan" in answer.err
    assert not git(ours, "ls-remote", "origin", "refs/heads/work")
