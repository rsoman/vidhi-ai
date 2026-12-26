"""The commands the container may ask the harness to run outside, and how they are run."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from vidhi.adapters.door import Allowed, open_door
from vidhi.adapters.git_bundle import make_bundle, take_bundle, work_copy
from vidhi.cli import box_client
from vidhi.core.box_commands import BoxAnswer, BoxCall, command_refusal, parse_call
from vidhi.core.claude_sign_in import SUBSCRIPTION
from vidhi.services import team_github
from vidhi.services.box_commands import HostCommands

from .test_door import MADE_UP, ask, folder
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
        ("harness-walkthrough-check", "--pr", "7"),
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
        ("harness-ledger", "commands", "7"),
        ("harness-architecture-review", "run"),
        ("harness-github", "--help"),
    ],
)
def test_nothing_else_is_run_outside(asked: tuple[str, ...]) -> None:
    """Other programs, and the parts of these that are not the team's, are refused."""
    assert command_refusal(call(*asked))


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"[]",
        b'{"program": "harness-ledger"}',
        json.dumps({"program": "p", "args": [1], "input": "", "branch": "", "head": ""}).encode(),
        json.dumps(
            {"program": "p", "args": [], "input": "", "branch": "", "head": "HEAD~1"}
        ).encode(),
        json.dumps({"program": "p", "args": [], "input": "", "branch": "-f", "head": ""}).encode(),
    ],
)
def test_a_broken_request_is_not_read(body: bytes) -> None:
    """Only a request of the expected shape is understood."""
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
    with open_door(folder / "door", Allowed((), SUBSCRIPTION, MADE_UP, run)):
        status, _, reply = ask(folder, path="/harness", body=json.dumps(body).encode())
    assert (status, json.loads(reply)) == (200, {"code": 3, "out": "out", "err": "err"})
    assert asked == [call(branch="work")]


@pytest.mark.parametrize("program", ["git", "harness-step"])
def test_the_door_records_a_refused_command(folder: Path, program: str) -> None:
    """A command that is not the team's is not run, and the refusal is kept."""
    body = {"program": program, "args": ["x"], "input": "", "branch": "", "head": ""}
    body["bundle"] = ""
    ran: list[BoxCall] = []
    allowed = Allowed((), SUBSCRIPTION, MADE_UP, lambda c: ran.append(c) or BoxAnswer(0, "", ""))
    with open_door(folder / "door", allowed) as door:
        status, _, _ = ask(folder, path="/harness", body=json.dumps(body).encode())
    assert (status, ran) == (403, [])
    assert door.refusals


def git(where: Path, *words: str) -> str:
    """Run git in a folder and give what it said."""
    named = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    command = ["git", "-C", str(where), *named, *words]
    done = subprocess.run(command, check=True, capture_output=True, text=True)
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
    host(places)(sent(box, "harness-ledger", "show", "7"))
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
    allowed = Allowed((), SUBSCRIPTION, MADE_UP, run)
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
    monkeypatch.setattr(HostCommands, "_command", lambda *_: BoxAnswer(0, "", ""))
    run = host(places)
    assert run(call("harness-github", "push", branch="work")).code == 0
    assert run(call("harness-github", "push", branch="second")).code == 1
    assert run(call("harness-github", "describe", "7", branch="work")).code == 0
