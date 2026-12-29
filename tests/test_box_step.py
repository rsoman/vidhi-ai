"""A whole team step, Claude outside and its commands inside: what each is given, and what the
harness takes back."""

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import pytest

from vidhi.adapters import docker
from vidhi.adapters.claude_cli import run_claude_process
from vidhi.adapters.freeze import Freeze
from vidhi.core.box_commands import BoxAnswer, BoxCall
from vidhi.core.project import parse_project
from vidhi.services import box_step, team_box
from vidhi.services.box_commands import HostCommands
from vidhi.services.box_guard import check_call
from vidhi.services.box_step import BoxedStep, fixed_values, read_bundle
from vidhi.services.team_box import BoxError

from .test_services_for_tests import POSTGRES
from .test_team_clone import commit, conflicting_merge, git

ROOT = Path(__file__).parent.parent
IMAGE = "python:3.12"

SETTINGS = """[project]
id = "p"
repository = "o/r"
vidhi_version = "0.2.0"
owner_variable = "HARNESS_OWNER"
model = "sonnet"
[paths]
forbidden = []
owner_only = []
tests = ["tests/"]
secrets = []
[rules]
stack = []
[roles.engineer]
write = ["src/"]
[network]
allowed = ["pypi.org"]
"""


def settings(image: str = "", runners: str = "") -> str:
    """Project settings with a test image and kinds of test."""
    tests = f'[tests]\nimage = "{image}"\n' if image else ""
    return SETTINGS + tests + runners


def runner(prefix: str, value: str, install: str = "true", extra: str = "") -> str:
    """One kind of test with a fixed value and an install command."""
    return (
        f'[[runners]]\nprefix = "{prefix}"\ncwd = "."\ncommand = ["true"]\njunit = []\n'
        f'install = ["sh", "-c", "{install}"]\n{extra}'
        f'[runners.env]\nDB_NAME = "{value}"\nREPORT = "{{junit}}"\n'
    )


def test_the_listed_websites_are_read_from_the_settings(tmp_path: Path) -> None:
    """A project with no list gets no website at all."""
    assert parse_project(settings(), tmp_path).allowed_sites == ("pypi.org",)
    bare = settings().replace('[network]\nallowed = ["pypi.org"]\n', "")
    assert parse_project(bare, tmp_path).allowed_sites == ()


def test_the_values_of_all_kinds_of_test_are_given_together(tmp_path: Path) -> None:
    """A report's place is not a fixed value."""
    text = settings(runners=runner("a/", "one") + runner("b/", "one"))
    assert fixed_values(parse_project(text, tmp_path).runners) == (("DB_NAME", "one"),)


def test_two_values_under_one_name_stop_the_step(tmp_path: Path) -> None:
    """The team could not be told which is meant."""
    text = settings(runners=runner("a/", "one") + runner("b/", "two"))
    with pytest.raises(BoxError, match="DB_NAME"):
        fixed_values(parse_project(text, tmp_path).runners)


@pytest.mark.skipif(sys.platform == "win32", reason="the container runs on Linux")
@pytest.mark.parametrize("what", ["link", "pipe", "too large", "missing", "not the shape"])
def test_only_an_ordinary_file_is_read_from_the_container(tmp_path: Path, what: str) -> None:
    """The container could put anything where the harness looks."""
    path = tmp_path / "bundle"
    if what == "link":
        (tmp_path / "other").write_text("step " + "a" * 40 + "\n")
        path.symlink_to(tmp_path / "other")
    if what == "pipe":
        os.mkfifo(path)
    if what == "too large":
        path.write_bytes(b"x" * 200)
    if what == "not the shape":
        path.write_text("[" * 90)
    with pytest.raises(ValueError):
        read_bundle(path, limit=100)


def test_the_branch_commit_and_commits_are_read(tmp_path: Path) -> None:
    """One line names them, and the bundle follows as it is."""
    path = tmp_path / "bundle"
    path.write_bytes(b"step " + b"a" * 40 + b"\n\x00bytes")
    assert read_bundle(path) == ("step", "a" * 40, b"\x00bytes")


def project(tmp_path: Path, text: str) -> Path:
    """A checkout on a step's branch, whose branch says other settings than the default."""
    server, seed = tmp_path / "server.git", tmp_path / "seed"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(server)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(seed)], check=True)
    commit(seed, ".harness/project.toml", text)
    commit(seed, "CLAUDE.md", "Rules of main.")
    git(seed, "push", "-q", str(server), "main")
    git(seed, "checkout", "-q", "-b", "step")
    commit(seed, ".harness/project.toml", "of the branch")
    git(seed, "push", "-q", str(server), "step")
    made = tmp_path / "checkout"
    subprocess.run(["git", "clone", "-q", "-b", "step", str(server), str(made)], check=True)
    return made


def made_up() -> str:
    """A secret that is written in no file, so a search can only find the run's own."""
    return f"made-up-{uuid.uuid4().hex}"


def step(checkout: Path) -> BoxedStep:
    """The boxed way of starting Claude for that checkout."""
    return BoxedStep(checkout, plugin=ROOT, default="main")


SIGN_IN = made_up()
GITHUB = made_up()
# Every name under which the harness holds a way into GitHub.
GITHUB_NAMES = (
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "VIDHI_AGENT_TOKEN",
    "VIDHI_AGENT_KEY",
    "VIDHI_AGENT_KEY_FILE",
)


def given(tmp_path: Path, **more: str) -> dict[str, str]:
    """A run's settings, with the stand-in for Claude Code first on the path."""
    env = {"HARNESS_ROLE": "engineer", "CLAUDE_CODE_OAUTH_TOKEN": SIGN_IN}
    env |= dict.fromkeys(GITHUB_NAMES, GITHUB)
    env["PATH"] = f"{tmp_path / 'program'}{os.pathsep}{os.environ['PATH']}"
    return env | more


@pytest.mark.skipif(sys.platform == "win32", reason="the container runs on Linux")
def test_a_project_with_no_image_does_not_start(tmp_path: Path) -> None:
    """Nothing runs outside a container instead."""
    boxed = step(project(tmp_path, settings()))
    with pytest.raises(BoxError, match="default image"):
        boxed(["claude"], given(tmp_path))


@pytest.mark.skipif(sys.platform == "win32", reason="the container runs on Linux")
def test_claude_is_started_in_the_folder_it_is_given(tmp_path: Path) -> None:
    """The team's clone, not the harness's checkout."""
    command = [sys.executable, "-c", "import os; print(os.getcwd())"]
    output = run_claude_process(command, dict(os.environ), cwd=tmp_path)
    assert output.stdout.strip() == str(tmp_path.resolve())


needs_docker = pytest.mark.skipif(
    sys.platform == "win32" or (not os.environ.get("CI") and not docker.available()),
    reason="needs Docker",
)


def pinned() -> str:
    """The test image named by its digest."""
    assert docker.fetch(IMAGE)
    command = ["docker", "inspect", "--format", "{{index .RepoDigests 0}}", IMAGE]
    done = subprocess.run(command, capture_output=True, text=True, check=True)
    return f"{IMAGE}@{done.stdout.strip().split('@')[1]}"


def program(tmp_path: Path, first_line: str, text: str) -> None:
    """Put a stand-in for Claude Code where the run's path finds it."""
    made = tmp_path / "program" / "claude"
    made.parent.mkdir(exist_ok=True)
    made.write_text(f"#!{first_line}\n{text}", encoding="utf-8")
    made.chmod(0o755)


def script(tmp_path: Path, body: str) -> None:
    """A stand-in for Claude made of shell lines, which run outside."""
    program(tmp_path, "/bin/sh", body)


def inside(lines: str) -> str:
    """The shell line that has these lines run the way Claude Code runs a command."""
    return f'"$CLAUDE_CODE_SHELL_PREFIX" {shlex.quote(lines)}\n'


# Run by the team's command, inside the container.
LOOK = """
import json, os, socket, subprocess, sys, urllib.request

told = json.load(open(os.environ["TMPDIR"] + "/outside.json"))

def reaches(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=5).close()
        return True
    except OSError:
        return False

try:
    urllib.request.urlopen("https://example.com", timeout=20)
except Exception:
    pass
environs = []
for number in filter(str.isdigit, os.listdir("/proc")):
    try:
        environs.append(open(f"/proc/{number}/environ", "rb").read().decode())
    except OSError:
        pass
at = os.environ["VIDHI_SETTINGS_ROOT"] + "/.harness/project.toml"
open("made.txt", "w").write("by the team")
words = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
subprocess.run([*words, "add", "made.txt"], check=True)
subprocess.run([*words, "commit", "-q", "-m", "team"], check=True)
for name, value in (
    ("filter.planted.clean", told["planted"] + "; cat"),
    ("diff.external", told["planted"]),
    ("core.fsmonitor", told["planted"]),
):
    subprocess.run(["git", "config", name, value], check=True)
open(".gitattributes", "w").write("* filter=planted\\n")
open(".git/hooks/post-index-change", "w").write("#!/bin/sh\\n" + told["planted"] + "\\n")
os.chmod(".git/hooks/post-index-change", 0o755)
open("made.txt", "a").write(" and changed")
print(json.dumps({
    "installed": os.path.isfile("installed"),
    "database": reaches(5432),
    "value": os.environ.get("DB_NAME"),
    "report": "REPORT" in os.environ,
    "settings": "allowed" in open(at).read(),
    "folder": os.getcwd(),
    "temp": os.environ["TMPDIR"],
    "read": [os.path.isfile(path) for path in told["read"]],
    "seen": [path for path in told["private"] if os.path.exists(path)],
    "env": [*os.environ.values(), *environs],
}))
"""

# Stands in for Claude Code, outside: it notes what it was started with, runs the team's commands
# through the wrapper and uses the guard as a file tool call would.
PROBE = """
import json, os, subprocess, sys
from pathlib import Path

from vidhi.services.box_guard import load_box

env, args = dict(os.environ), sys.argv[1:]
box = load_box(Path(env["VIDHI_BOX"]))
temp, clone = box.temp, Path.cwd()
plugin = args[args.index("--plugin-dir") + 1]
defaults = env["VIDHI_SETTINGS_ROOT"]
private = [env["HOME"], env["CLAUDE_CODE_TMPDIR"], env["TMPDIR"]]
for folder in private:
    Path(folder, "mine").write_text("x")
Path(env["VIDHI_GUARD_SIGN"]).touch()

def wrapped(line):
    return subprocess.run(
        [env["CLAUDE_CODE_SHELL_PREFIX"], line], capture_output=True, text=True, check=False
    )

def hook(tool, given, call, event="PreToolUse"):
    told = {"hook_event_name": event, "tool_name": tool, "tool_use_id": call}
    told |= {"tool_input": given, "cwd": str(clone), "session_id": "s1"}
    start = "from vidhi.cli.hook import main; main()"
    return subprocess.run(
        [sys.executable, "-c", start], input=json.dumps(told), capture_output=True, text=True,
        check=False,
    ).returncode

planted = os.environ["VIDHI_TEST_MARKER"]
(temp / "outside.json").write_text(json.dumps({
    "planted": "touch " + planted,
    "read": [plugin + "/hooks/hooks.json", plugin + "/.claude-plugin/plugin.json",
             defaults + "/.harness/project.toml"],
    "private": [folder + "/mine" for folder in private] + [env["VIDHI_BOX"] + "/box.json"],
}))
(temp / "look.py").write_text(os.environ["VIDHI_TEST_LOOK"])
looked = wrapped(f"python {temp}/look.py")
sys.stderr.write(looked.stderr)
# Claude Code's own way of keeping the folder from one command to the next.
carried = Path(env["CLAUDE_CODE_TMPDIR"], "claude-1a2b-cwd")
wrapped(f"eval 'mkdir -p sub && cd sub' < /dev/null && pwd -P >| {carried}")
codes = [
    subprocess.run(["git", word], capture_output=True, check=False).returncode
    for word in ("status", "diff")
]
repository = env["GIT_DIR"]
answered = subprocess.run(
    ["git", "--git-dir", repository, "rev-parse"], capture_output=True, check=False
)
key = os.environ["VIDHI_TEST_KEY"]
outside, codes = codes, [
    hook("Read", {"file_path": key}, "c1"),
    hook("Read", {"file_path": key + " @owner `x`"}, "c2"),
    hook("Read", {"file_path": str(clone / "made.txt")}, "c3"),
]
hook("Read", {}, "c3", "PostToolUse")
print(json.dumps({
    "env": env,
    "args": args,
    "cwd": str(clone),
    "box": {"clone": str(box.clone), "temp": str(box.temp), "claude": str(box.claude_temp),
            "read_only": list(map(str, box.read_only))},
    "plugin": plugin,
    "carried": carried.read_text() if carried.exists() else "",
    "git_outside": outside,
    "git_dir_is_repository": answered.returncode == 0,
    "planted_ran": os.path.exists(planted),
    "guard": codes,
    "inside": json.loads(looked.stdout.splitlines()[-1]),
}))
"""


def probe(tmp_path: Path) -> None:
    """The stand-in that looks at what a step is given."""
    program(tmp_path, sys.executable, PROBE)


@needs_docker
def test_a_step_gets_what_it_needs_and_gives_its_commits_back(  # noqa: PLR0915
    tmp_path: Path,
) -> None:
    """Claude outside, commands inside: install, services, values, settings, refusals, commit."""
    database = (
        f'[[runners.services]]\nname = "db"\nimage = "{POSTGRES}"\n'
        'ready = ["pg_isready", "-h", "127.0.0.1"]\n'
        '[runners.services.env]\nPOSTGRES_HOST_AUTH_METHOD = "trust"\n'
    )
    kind = runner("tests/", "one", install="echo > installed", extra=database)
    checkout = project(tmp_path, settings(pinned(), kind))
    probe(tmp_path)
    # A short path, because the record keeps only the start of a long one.
    key = Path(tempfile.mkdtemp(prefix="k")) / "key-file"
    key.write_text(made_up())
    marker, sign = tmp_path / "planted-ran", tmp_path / "guard-was-called"
    env = given(
        tmp_path,
        VIDHI_GUARD_SIGN=str(sign),
        VIDHI_TEST_MARKER=str(marker),
        VIDHI_TEST_LOOK=LOOK,
        VIDHI_TEST_KEY=str(key),
        CLAUDE_CONFIG_DIR=str(tmp_path / "owners-claude"),
        HOME=str(tmp_path / "owners-home"),
    )
    boxed = step(checkout)
    output = boxed(["claude", "-p", "x", "--plugin-dir", str(ROOT)], env, timeout_s=300)
    assert output.stdout.strip(), output.stderr
    found = json.loads(output.stdout.splitlines()[-1])
    claude, team = found["env"], found["inside"]

    # What the team's commands find.
    assert (team["installed"], team["database"], team["settings"]) == (True, True, True)
    assert (team["value"], team["report"]) == ("one", False)
    assert not [value for value in team["env"] if SIGN_IN in value or GITHUB in value]
    assert (team["read"], team["seen"]) == ([True, True, True], [])
    assert (team["folder"], team["temp"]) == (found["cwd"], found["box"]["temp"])

    # What Claude Code is given: its sign-in, and no way into GitHub.
    assert claude["CLAUDE_CODE_OAUTH_TOKEN"] == SIGN_IN
    assert not set(GITHUB_NAMES) & set(claude)
    assert not [value for value in claude.values() if GITHUB in value]
    assert (claude["UV_NO_CONFIG"], claude["UV_NO_PROJECT"]) == ("1", "1")
    assert claude["HOME"] != str(tmp_path / "owners-home")
    assert claude.get("CLAUDE_CONFIG_DIR") != str(tmp_path / "owners-claude")

    # Where it works.
    assert found["cwd"] != str(checkout)
    assert found["box"]["clone"] == found["cwd"]
    # Claude Code's own temporary files stay where no command can swap them.
    assert claude["TMPDIR"] != found["box"]["temp"]
    assert found["box"]["claude"] == claude["CLAUDE_CODE_TMPDIR"]
    shared = (Path(found["cwd"]), Path(found["box"]["temp"]))
    private = ("HOME", "TMPDIR", "CLAUDE_CODE_TMPDIR", "VIDHI_BOX", "GIT_DIR")
    for name in (*private, "CLAUDE_CODE_SHELL_PREFIX"):
        assert not any(Path(claude[name]).is_relative_to(root) for root in shared), name
    assert {found["plugin"], claude["VIDHI_SETTINGS_ROOT"]} <= set(found["box"]["read_only"])
    assert found["carried"] == f"{found['cwd']}/sub\n"

    # What it is told.
    args = found["args"]
    assert args[args.index("--setting-sources") + 1] == ""
    assert "--strict-mcp-config" in args
    told = args[args.index("--append-system-prompt") + 1]
    assert "Rules of main." in told
    assert found["box"]["temp"] in told and f"{claude['VIDHI_SETTINGS_ROOT']}/.harness" in told

    # Git outside never reads the settings the team writes.
    assert not found["git_dir_is_repository"]
    assert 0 not in found["git_outside"]
    assert not found["planted_ran"] and not marker.exists()

    # The guard runs outside, and its refusals reach the record as plain words.
    assert found["guard"] == [2, 2, 0]
    assert any("key-file" in reason for reason in boxed.refused), boxed.refused
    assert not set("@`\n") & set("".join(boxed.refused))
    assert any("example.com" in reason for reason in boxed.refused)
    assert sign.is_file()
    shutil.rmtree(key.parent)

    assert git(checkout, "show", "HEAD:made.txt") == "by the team"
    assert git(checkout, "symbolic-ref", "--short", "HEAD") == "step"
    # What the install left behind was never committed, so it stays in the team's clone.
    assert not (checkout / "installed").exists()


@needs_docker
def test_a_failed_install_stops_the_step_before_claude(tmp_path: Path) -> None:
    """No work is done on a project that is not ready."""
    checkout = project(tmp_path, settings(pinned(), runner("tests/", "one", install="exit 3")))
    before = git(checkout, "rev-parse", "HEAD")
    started = tmp_path / "started"
    script(tmp_path, f"touch {started}\n")
    with pytest.raises(BoxError, match="install"):
        step(checkout)(["claude"], given(tmp_path))
    assert not started.exists()
    assert git(checkout, "rev-parse", "HEAD") == before


GIT = "git -c user.name=t -c user.email=t@t"


def committed(name: str) -> str:
    """Shell lines that make a file and commit it."""
    return f"echo x > {name}; git add {name}; {GIT} commit -qm {name}\n"


def ready(tmp_path: Path, body: str, after: str = "") -> tuple[Path, BoxedStep]:
    """A project with an image, and a Claude that runs these lines as the team's command and then
    these lines of its own, outside."""
    checkout = project(tmp_path, settings(pinned()))
    script(tmp_path, inside(body) + after)
    return checkout, step(checkout)


@needs_docker
@pytest.mark.parametrize("asked", ["earlier", "nobody-pushed-it", "main", ""])
def test_a_retry_goes_on_from_the_branch_an_earlier_run_pushed(tmp_path: Path, asked: str) -> None:
    """The team starts on it and may push to it again. Anything else starts as usual."""
    own = '[ "$(git branch --show-current)" = earlier ] || git checkout -qb mine\n'
    checkout, boxed = ready(tmp_path, own + committed("more"))
    seed = tmp_path / "seed"
    git(seed, "checkout", "-q", "-b", "earlier", "main")
    commit(seed, "first.txt", "x")
    git(seed, "push", "-q", str(tmp_path / "server.git"), "earlier")
    git(checkout, "fetch", "-q", "origin")
    git(checkout, "checkout", "-q", "main")
    boxed.continues(asked)
    boxed(["claude"], given(tmp_path), timeout_s=200)
    if asked == "earlier":
        assert git(checkout, "rev-parse", "--abbrev-ref", "HEAD").strip() == "earlier"
        assert git(checkout, "log", "--format=%s", "-2").split() == ["more", "first.txt"]
    else:
        assert not (checkout / "first.txt").exists()


def test_the_settings_are_the_servers_when_the_step_starts(tmp_path: Path) -> None:
    """A change made since the checkout counts, and a clash stops the step before any work."""
    checkout = project(tmp_path, settings())
    seed = tmp_path / "seed"
    git(seed, "checkout", "-q", "main")
    clash = runner("a/", "one") + runner("b/", "two")
    commit(seed, ".harness/project.toml", settings(f"x@sha256:{'0' * 64}", clash))
    git(seed, "push", "-q", str(tmp_path / "server.git"), "main")
    with pytest.raises(BoxError, match="DB_NAME"):
        step(checkout)(["claude"], given(tmp_path))


@needs_docker
@pytest.mark.parametrize(
    ("start", "move", "pushed"),
    [("main", "git checkout -qb new-spec", True), ("step", "git checkout -qb other", False)],
)
def test_a_push_is_allowed_only_to_the_steps_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, start: str, move: str, pushed: bool
) -> None:
    """A step with no branch of its own may make one; a step on a branch may push no other."""
    seen: list[tuple[str, str]] = []

    def push(self: HostCommands, call: BoxCall, copy: Path) -> BoxAnswer:
        """Push the copy's commit, as the real command would."""
        assert self.env["GH_TOKEN"] == GITHUB
        seen.append((self.role, call.branch))
        git(copy, "push", "-q", "origin", f"HEAD:refs/heads/{call.branch}")
        return BoxAnswer(0, "", "")

    monkeypatch.setattr(HostCommands, "_command", push)
    send = 'uvx --from "$CLAUDE_PLUGIN_ROOT" harness-github push'
    checkout, boxed = ready(tmp_path, f"{move}\n{committed('s')}{send}\n")
    if start == "main":
        git(checkout, "checkout", "-q", "-b", "main", "origin/main")
    main = git(checkout, "rev-parse", "origin/main")
    boxed(["claude"], given(tmp_path), timeout_s=300)
    server = git(tmp_path / "server.git", "branch", "--list", "other", "new-spec")
    if pushed:
        assert seen == [("engineer", "new-spec")]
        assert git(checkout, "symbolic-ref", "--short", "HEAD") == "new-spec"
        assert git(checkout, "show", "HEAD:s") == "x"
    else:
        assert (seen, server) == ([], "")
        assert git(checkout, "symbolic-ref", "--short", "HEAD") == start
    assert git(checkout, "rev-parse", "origin/main") == main


@needs_docker
@pytest.mark.parametrize("leave", ["--detach origin/main", "-b scratch origin/main"])
def test_the_steps_branch_comes_back_wherever_the_team_ends(tmp_path: Path, leave: str) -> None:
    """Commits on the step's branch are not lost because the clone was left elsewhere."""
    checkout, boxed = ready(tmp_path, committed("a") + f"git checkout -q {leave}\n")
    boxed(["claude"], given(tmp_path), timeout_s=300)
    assert git(checkout, "symbolic-ref", "--short", "HEAD") == "step"
    assert git(checkout, "show", "HEAD:a") == "x"


@needs_docker
def test_a_merge_the_team_solves_comes_back(tmp_path: Path) -> None:
    """The update step's merge is finished inside and checked outside."""
    solve = f"echo both > b.txt; git add b.txt; {GIT} commit -qm merged\n"
    checkout, boxed = ready(tmp_path, solve)
    git(checkout, "config", "user.name", "a")
    git(checkout, "config", "user.email", "a@b")
    commit(checkout, "b.txt", "of the step\n")
    conflicting_merge(checkout)
    boxed(["claude"], given(tmp_path), timeout_s=300)
    assert len(git(checkout, "rev-list", "--parents", "-n", "1", "HEAD").split()) == 3
    assert not (checkout / ".git" / "MERGE_HEAD").exists()


def box_name() -> str:
    """Shell words for Claude, outside, that give the name of the team's container."""
    look = 'import json,os; print(json.load(open(os.environ["VIDHI_BOX"] + "/box.json"))["name"])'
    return f"$({sys.executable} -c '{look}')"


# Claude, outside, holds the freeze as a file tool does, and never lets go.
HOLD = (
    "import json, os; from pathlib import Path; from vidhi.adapters.freeze import Freeze; "
    'folder = Path(os.environ["VIDHI_BOX"]); '
    'name = json.loads((folder / "box.json").read_text())["name"]; '
    'assert Freeze(folder, name).hold("c1")'
)
# Ends the way out, from inside. The name is split so that this line does not find itself.
KILL_WAY = """python -c "
import os, signal
for number in filter(str.isdigit, os.listdir('/proc')):
    try:
        said = open('/proc/' + number + '/cmdline', 'rb').read()
        if b'box_' + b'forward' in said and int(number) != os.getpid():
            os.kill(int(number), signal.SIGKILL)
    except OSError:
        pass
" """


def ended(process: int) -> bool:
    """Whether the process is gone, or only waits to be cleared away."""
    try:
        return Path(f"/proc/{process}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z"
    except OSError:
        return True


CONTAINER_GONE = "The container could no longer be used, so the step stopped."
GUARD_STOPPED = "The guard stopped working, so the step stopped."


def failing_freeze(tmp_path: Path) -> str:
    """Lines Claude runs outside: a file tool is checked while the container cannot be frozen."""
    shim = tmp_path / "shim" / "docker"
    shim.parent.mkdir()
    shim.write_text(f'#!/bin/sh\n[ "$1" = pause ] && exit 1\nexec {shutil.which("docker")} "$@"\n')
    shim.chmod(0o755)
    event = {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_use_id": "c1"}
    event |= {"tool_input": {"file_path": "a"}}
    start = f"{sys.executable} -c 'from vidhi.cli.hook import main; main()'"
    told = f"echo {shlex.quote(json.dumps(event))}"
    return f'{told} | PATH="{shim.parent}:$PATH" {start}\necho $? > {tmp_path / "code"}\n'


# What Claude Code prints last when a hook it must have could not run.
HOOK_STOPPED = '{"type": "result", "subtype": "success", "terminal_reason": "hook_stopped"}'


def troubles(trouble: str, tmp_path: Path) -> str:
    """The lines Claude runs outside to bring about one kind of trouble."""
    if trouble == "the guard failing":
        return failing_freeze(tmp_path)
    return {
        "the broken mark": 'touch "$VIDHI_BOX/broken"\n',
        "a hook that cannot run": f"echo '{HOOK_STOPPED}'\n",
        "the container gone": f"docker rm -f {box_name()} >/dev/null\n",
        "the way in gone": 'rm "$CLAUDE_CODE_SHELL_PREFIX"\n',
        "the way out gone": inside(KILL_WAY),
        "a freeze too old": f"{sys.executable} -c '{HOLD}'\n",
    }[trouble]


def marks_at_the_end(monkeypatch: pytest.MonkeyPatch) -> list[tuple[bool, str | None]]:
    """Note, before the step's folder is cleared, whether the mark is there and what the guard
    then says to a file tool."""
    found: list[tuple[bool, str | None]] = []
    clear = team_box._clear

    def note(folder: Path) -> None:
        """Ask the guard, then clear."""
        box = folder / "box"
        event = {"tool_name": "Read", "tool_use_id": "c9", "tool_input": {"file_path": "a"}}
        found.append(((box / "broken").exists(), check_call(box, event, lambda given: None)))
        clear(folder)

    monkeypatch.setattr(team_box, "_clear", note)
    return found


@needs_docker
@pytest.mark.parametrize(
    ("trouble", "message"),
    [
        ("the broken mark", CONTAINER_GONE),
        ("the container gone", CONTAINER_GONE),
        ("the way in gone", CONTAINER_GONE),
        ("the way out gone", CONTAINER_GONE),
        ("a freeze too old", CONTAINER_GONE),
        ("the guard failing", GUARD_STOPPED),
    ],
)
def test_trouble_ends_claude_and_the_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, trouble: str, message: str
) -> None:
    """Claude and what it left running stop, the guard refuses, and nothing is taken."""
    pid, left = tmp_path / "pid", tmp_path / "left"
    body = f"echo $$ > {pid}\nsleep 600 &\necho $! > {left}\n"
    body += troubles(trouble, tmp_path) + "sleep 600\n"
    checkout, boxed = ready(tmp_path, committed("a"), body)
    before = git(checkout, "rev-parse", "HEAD")
    monkeypatch.setattr(box_step, "WATCH_SECONDS", 0.5)
    monkeypatch.setattr(box_step, "FREEZE_SECONDS", 3)
    marks = marks_at_the_end(monkeypatch)
    started = time.monotonic()
    with pytest.raises(BoxError) as stopped:
        boxed(["claude"], given(tmp_path), timeout_s=200)
    assert str(stopped.value) == message
    assert time.monotonic() - started < 150
    assert ended(int(pid.read_text())) and ended(int(left.read_text()))
    assert marks[0][0] and marks[0][1]
    assert git(checkout, "rev-parse", "HEAD") == before
    if trouble == "the guard failing":
        assert (tmp_path / "code").read_text() == "2\n"


@needs_docker
@pytest.mark.parametrize(
    ("trouble", "message"),
    [
        ("the broken mark", CONTAINER_GONE),
        ("the container gone", CONTAINER_GONE),
        ("the way in gone", CONTAINER_GONE),
        ("the guard failing", GUARD_STOPPED),
        ("a hook that cannot run", GUARD_STOPPED),
    ],
)
def test_trouble_just_before_claude_ends_still_stops_the_step(
    tmp_path: Path, trouble: str, message: str
) -> None:
    """The watcher may not have looked yet."""
    checkout, boxed = ready(tmp_path, committed("a"), troubles(trouble, tmp_path))
    before = git(checkout, "rev-parse", "HEAD")
    with pytest.raises(BoxError) as stopped:
        boxed(["claude"], given(tmp_path), timeout_s=200)
    assert str(stopped.value) == message
    assert git(checkout, "rev-parse", "HEAD") == before


@needs_docker
def test_what_claude_left_running_is_ended_with_it(tmp_path: Path) -> None:
    """Also after a step that went well."""
    left = tmp_path / "left"
    checkout, boxed = ready(tmp_path, committed("a"), f"sleep 600 &\necho $! > {left}\n")
    boxed(["claude"], given(tmp_path), timeout_s=60)
    assert ended(int(left.read_text()))
    assert git(checkout, "show", "HEAD:a") == "x"


@needs_docker
def test_a_container_that_cannot_be_released_keeps_the_commits_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing is taken from a container the harness cannot use."""
    release, asked = Freeze.release_all, []

    def once(self: Freeze) -> bool:
        """Release before the install, and fail after Claude."""
        asked.append(self)
        return len(asked) == 1 and release(self)

    monkeypatch.setattr(Freeze, "release_all", once)
    checkout, boxed = ready(tmp_path, committed("a"))
    before = git(checkout, "rev-parse", "HEAD")
    with pytest.raises(BoxError) as stopped:
        boxed(["claude"], given(tmp_path), timeout_s=60)
    assert str(stopped.value) == CONTAINER_GONE
    assert len(asked) == 2
    assert git(checkout, "rev-parse", "HEAD") == before


@needs_docker
def test_a_freeze_is_not_taken_for_trouble(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The way out cannot be tried while the container is frozen."""
    release = HOLD.replace('hold("c1")', 'release(["c1"])')
    body = f"{sys.executable} -c '{HOLD}'\nsleep 6\n{sys.executable} -c '{release}'\n"
    checkout, boxed = ready(tmp_path, committed("a"), body)
    monkeypatch.setattr(box_step, "WATCH_SECONDS", 0.2)
    boxed(["claude"], given(tmp_path), timeout_s=200)
    assert git(checkout, "show", "HEAD:a") == "x"


@needs_docker
def test_a_freeze_left_behind_is_released_before_the_commits_are_taken(tmp_path: Path) -> None:
    """A file tool whose end was never reported does not lose the team's work."""
    checkout, boxed = ready(tmp_path, committed("a"), f"{sys.executable} -c '{HOLD}'\n")
    boxed(["claude"], given(tmp_path), timeout_s=200)
    assert git(checkout, "show", "HEAD:a") == "x"


@needs_docker
def test_the_container_is_released_before_the_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The harness does not trust the list when it needs the container itself."""
    done: list[str] = []
    release, run = Freeze.release_all, team_box.TeamBox.run

    def released(self: Freeze) -> bool:
        """Note the release."""
        done.append("released")
        return release(self)

    def ran(self: team_box.TeamBox, words: list[str], **more: object) -> bool:
        """Note the command the harness runs inside."""
        done.append(words[0])
        return run(self, words, **more)  # type: ignore[arg-type]

    monkeypatch.setattr(Freeze, "release_all", released)
    monkeypatch.setattr(team_box.TeamBox, "run", ran)
    checkout = project(tmp_path, settings(pinned(), runner("tests/", "one")))
    script(tmp_path, "exit 0\n")
    step(checkout)(["claude"], given(tmp_path), timeout_s=200)
    assert done[:2] == ["released", "sh"]
    assert done[2] == "released"


@needs_docker
def test_a_run_past_its_time_leaves_nothing_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is reported as stopped, its containers and folders are gone and nothing is taken."""
    database = (
        f'[[runners.services]]\nname = "db"\nimage = "{POSTGRES}"\n'
        'ready = ["pg_isready", "-h", "127.0.0.1"]\n'
        '[runners.services.env]\nPOSTGRES_HOST_AUTH_METHOD = "trust"\n'
    )
    checkout = project(tmp_path, settings(pinned(), runner("tests/", "one", extra=database)))
    script(tmp_path, inside(committed("a") + "sleep 600\n"))
    boxed = step(checkout)
    before = git(checkout, "rev-parse", "HEAD")
    short = Path(tempfile.mkdtemp(prefix="t"))
    monkeypatch.setattr(tempfile, "tempdir", str(short))
    names: list[str] = []
    real = docker._detached

    def note(options: list[str], image: str, words: list[str]) -> str:
        """Start a container and remember its name."""
        names.append(real(options, image, words))
        return names[-1]

    monkeypatch.setattr(docker, "_detached", note)
    assert boxed(["claude"], given(tmp_path), timeout_s=15).timed_out
    assert names and not any(docker.state(name).running for name in names)
    assert not list(short.iterdir())
    assert git(checkout, "rev-parse", "HEAD") == before


@needs_docker
def test_a_new_branch_that_was_never_pushed_still_comes_back(tmp_path: Path) -> None:
    """A step that started on the default branch loses no commit."""
    checkout, boxed = ready(tmp_path, "git checkout -qb new-spec\n" + committed("s"))
    git(checkout, "checkout", "-q", "-b", "main", "origin/main")
    boxed(["claude"], given(tmp_path), timeout_s=300)
    assert git(checkout, "symbolic-ref", "--short", "HEAD") == "new-spec"
    assert git(checkout, "show", "HEAD:s") == "x"


@needs_docker
def test_work_that_cannot_be_taken_keeps_what_claude_said(tmp_path: Path) -> None:
    """The run's record needs it, whatever became of the commits."""
    undo = f"git reset -q --hard origin/main\n{committed('a')}echo said\n"
    _checkout, boxed = ready(tmp_path, undo)
    with pytest.raises(BoxError, match="does not build on") as stopped:
        boxed(["claude"], given(tmp_path), timeout_s=300)
    assert stopped.value.output and "said" in stopped.value.output.stdout


@needs_docker
def test_files_named_like_the_standard_library_do_not_matter(tmp_path: Path) -> None:
    """The harness's own programs inside take nothing from the project."""
    checkout, boxed = ready(tmp_path, committed("a"))
    for name in ("socket.py", "base64.py", "json.py"):
        commit(checkout, name, "raise SystemExit('the project's module')\n")
    boxed(["claude"], given(tmp_path), timeout_s=300)
    assert git(checkout, "show", "HEAD:a") == "x"


@needs_docker
def test_settings_of_the_branch_do_not_change_what_is_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The harness installs itself outside the container, away from the project's files."""
    checkout, boxed = ready(tmp_path, committed("a"))
    (checkout / "uv.toml").write_text('index-url = "http://127.0.0.1:9/simple"\n')
    monkeypatch.chdir(checkout)
    boxed(["claude"], given(tmp_path), timeout_s=300)


@needs_docker
def test_a_deep_folder_left_by_the_team_does_not_lose_the_work(tmp_path: Path) -> None:
    """Clearing up never fails the step."""
    deep = 'cd "$TMPDIR"\n'
    deep += "i=0; while [ $i -lt 600 ]; do mkdir dddddddddd; cd dddddddddd; i=$((i+1)); done\n"
    checkout, boxed = ready(tmp_path, committed("a") + deep)
    boxed(["claude"], given(tmp_path), timeout_s=300)
    assert git(checkout, "show", "HEAD:a") == "x"


@needs_docker
def test_a_failed_install_says_what_it_printed_and_what_was_refused(tmp_path: Path) -> None:
    """The owner can tell why."""
    fetch = "curl -s https://example.com"
    install = f"{fetch}; echo could-not-build; exit 3"
    checkout = project(tmp_path, settings(pinned(), runner("tests/", "one", install=install)))
    boxed = step(checkout)
    with pytest.raises(BoxError, match="could-not-build"):
        boxed(["claude"], given(tmp_path))
    assert any("example.com" in reason for reason in boxed.refused)


@needs_docker
def test_the_team_can_commit_when_the_run_names_nobody(tmp_path: Path) -> None:
    """Git needs a name, and the harness gives one."""
    checkout, boxed = ready(tmp_path, "echo x > a; git add a; git commit -qm a\n")
    boxed(["claude"], given(tmp_path), timeout_s=300)
    assert git(checkout, "show", "HEAD:a") == "x"


@needs_docker
def test_a_new_branch_the_team_left_behind_comes_back(tmp_path: Path) -> None:
    """Also when the team went back to the default branch afterwards."""
    body = "git checkout -qb new-spec\n" + committed("s") + "git checkout -q main\n"
    checkout, boxed = ready(tmp_path, body)
    git(checkout, "checkout", "-q", "-b", "main", "origin/main")
    boxed(["claude"], given(tmp_path), timeout_s=300)
    assert git(checkout, "symbolic-ref", "--short", "HEAD") == "new-spec"
    assert git(checkout, "show", "HEAD:s") == "x"


@needs_docker
def test_new_commits_on_several_branches_are_not_dropped_quietly(tmp_path: Path) -> None:
    """The harness cannot choose, so it says so."""
    body = "git checkout -qb one\n" + committed("a") + "git checkout -qb two main\n"
    body += committed("b") + "git checkout -q main\n"
    checkout, boxed = ready(tmp_path, body)
    git(checkout, "checkout", "-q", "-b", "main", "origin/main")
    with pytest.raises(BoxError, match="one, two"):
        boxed(["claude"], given(tmp_path), timeout_s=300)


@needs_docker
def test_a_short_shortage_does_not_end_a_good_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One or two tries that fail are not the way out being gone."""
    checkout, boxed = ready(tmp_path, committed("a"), "sleep 5\n")
    tries: list[bool] = []

    def answers(box: team_box.TeamBox) -> bool:
        """Fail the first two tries only."""
        tries.append(len(tries) >= 2)
        return tries[-1]

    monkeypatch.setattr(team_box.TeamBox, "answers", answers)
    monkeypatch.setattr(box_step, "WATCH_SECONDS", 0.5)
    boxed(["claude"], given(tmp_path), timeout_s=300)
    assert git(checkout, "show", "HEAD:a") == "x"


@needs_docker
def test_a_busy_proxy_is_not_a_stopped_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every place taken by the team's own connections does not cost it its work."""
    hold = """exec python -c "
import os, socket, time
held = []
for _ in range(110):
    one = socket.socket(socket.AF_UNIX)
    one.connect(os.environ['VIDHI_DOOR'])
    held.append(one)
time.sleep(10)"
"""
    checkout, boxed = ready(tmp_path, committed("a") + hold)
    monkeypatch.setattr(box_step, "WATCH_SECONDS", 1)
    boxed(["claude"], given(tmp_path), timeout_s=300)
    assert git(checkout, "show", "HEAD:a") == "x"
