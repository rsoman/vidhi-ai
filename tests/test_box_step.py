"""A whole team step in the container: what it is given, and what the harness takes back."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from vidhi.adapters import docker
from vidhi.adapters.box_files import read_bundle
from vidhi.adapters.box_install import InstallError
from vidhi.adapters.door import Reach
from vidhi.core.box_commands import BoxAnswer, BoxCall
from vidhi.core.project import parse_project
from vidhi.services import team_box
from vidhi.services.box_commands import HostCommands
from vidhi.services.box_step import BoxedStep, fixed_values
from vidhi.services.team_box import BoxError

from .test_door import MADE_UP, service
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


def step(checkout: Path, claude: Path, reach: Reach | None = None) -> BoxedStep:
    """The boxed way of starting Claude for that checkout."""
    return BoxedStep(checkout, plugin=ROOT, claude=claude, default="main", reach=reach)


ENV = {"HARNESS_ROLE": "engineer", "CLAUDE_CODE_OAUTH_TOKEN": MADE_UP, "GH_TOKEN": MADE_UP}


@pytest.mark.skipif(sys.platform == "win32", reason="the container runs on Linux")
def test_a_project_with_no_image_does_not_start(tmp_path: Path) -> None:
    """Nothing runs outside a container instead."""
    boxed = step(project(tmp_path, settings()), tmp_path / "claude")
    with pytest.raises(BoxError, match="default image"):
        boxed(["claude"], ENV)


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


# Stands in for Claude Code: it uses what a step is given and commits.
PROBE = """#!/bin/sh
exec python - "$@" <<'END'
import json, os, socket, subprocess, sys, urllib.request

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
open("made.txt", "w").write("by the team")
words = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
subprocess.run([*words, "add", "made.txt"], check=True)
subprocess.run([*words, "commit", "-q", "-m", "team"], check=True)
at = os.environ["VIDHI_SETTINGS_ROOT"] + "/.harness/project.toml"
print(json.dumps({
    "installed": os.path.isfile("installed"),
    "database": reaches(5432),
    "value": os.environ.get("DB_NAME"),
    "report": "REPORT" in os.environ,
    "settings": "allowed" in open(at).read(),
    "told": sys.argv[sys.argv.index("--append-system-prompt") + 1],
    "env": list(os.environ.values()),
}))
END
"""


def probe(tmp_path: Path) -> Path:
    """The stand-in program."""
    made = tmp_path / "claude"
    made.write_text(PROBE, encoding="utf-8")
    made.chmod(0o755)
    return made


@needs_docker
def test_a_step_gets_what_it_needs_and_gives_its_commits_back(tmp_path: Path) -> None:
    """Install, services, values, the default branch's settings, refusals and the commit."""
    database = (
        f'[[runners.services]]\nname = "db"\nimage = "{POSTGRES}"\n'
        'ready = ["pg_isready", "-h", "127.0.0.1"]\n'
        '[runners.services.env]\nPOSTGRES_HOST_AUTH_METHOD = "trust"\n'
    )
    kind = runner("tests/", "one", install="echo > installed", extra=database)
    checkout = project(tmp_path, settings(pinned(), kind))
    with service() as claude:
        claude.hold.set()
        boxed = step(checkout, probe(tmp_path), Reach(claude.address))
        output = boxed(["claude", "-p", "x"], ENV, timeout_s=300)
    assert output.stdout.strip(), output.stderr
    found = json.loads(output.stdout.splitlines()[-1])
    assert (found["installed"], found["database"], found["settings"]) == (True, True, True)
    assert (found["value"], found["report"]) == ("one", False)
    assert "Rules of main." in found["told"] and ".harness" in found["told"]
    assert MADE_UP not in found["env"]
    assert any("example.com" in reason for reason in boxed.refused)
    assert git(checkout, "show", "HEAD:made.txt") == "by the team"
    assert git(checkout, "symbolic-ref", "--short", "HEAD") == "step"
    # What the install left behind was never committed, so it stays in the container.
    assert not (checkout / "installed").exists()


@needs_docker
def test_a_failed_install_stops_the_step_before_claude(tmp_path: Path) -> None:
    """No work is done on a project that is not ready."""
    checkout = project(tmp_path, settings(pinned(), runner("tests/", "one", install="exit 3")))
    before = git(checkout, "rev-parse", "HEAD")
    boxed = step(checkout, probe(tmp_path))
    with pytest.raises(BoxError, match="install"):
        boxed(["claude"], ENV)
    assert git(checkout, "rev-parse", "HEAD") == before


GIT = "git -c user.name=t -c user.email=t@t"


def committed(name: str) -> str:
    """Shell lines that make a file and commit it."""
    return f"echo x > {name}; git add {name}; {GIT} commit -qm {name}\n"


def script(tmp_path: Path, body: str) -> Path:
    """A stand-in for Claude made of shell lines."""
    made = tmp_path / "claude"
    made.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    made.chmod(0o755)
    return made


def ready(tmp_path: Path, body: str) -> tuple[Path, BoxedStep]:
    """A project with an image, and a step that runs these lines as Claude."""
    checkout = project(tmp_path, settings(pinned()))
    return checkout, step(checkout, script(tmp_path, body))


def test_the_settings_are_the_servers_when_the_step_starts(tmp_path: Path) -> None:
    """A change made since the checkout counts, and a clash stops the step before any work."""
    checkout = project(tmp_path, settings())
    seed = tmp_path / "seed"
    git(seed, "checkout", "-q", "main")
    clash = runner("a/", "one") + runner("b/", "two")
    commit(seed, ".harness/project.toml", settings(f"x@sha256:{'0' * 64}", clash))
    git(seed, "push", "-q", str(tmp_path / "server.git"), "main")
    with pytest.raises(BoxError, match="DB_NAME"):
        step(checkout, tmp_path / "claude")(["claude"], ENV)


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
        seen.append((self.role, call.branch))
        git(copy, "push", "-q", "origin", f"HEAD:refs/heads/{call.branch}")
        return BoxAnswer(0, "", "")

    monkeypatch.setattr(HostCommands, "_command", push)
    send = 'uvx --from "$CLAUDE_PLUGIN_ROOT" harness-github push'
    checkout, boxed = ready(tmp_path, f"{move}\n{committed('s')}{send}\n")
    if start == "main":
        git(checkout, "checkout", "-q", "-b", "main", "origin/main")
    main = git(checkout, "rev-parse", "origin/main")
    boxed(["claude"], ENV, timeout_s=300)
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
    boxed(["claude"], ENV, timeout_s=300)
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
    boxed(["claude"], ENV, timeout_s=300)
    assert len(git(checkout, "rev-list", "--parents", "-n", "1", "HEAD").split()) == 3
    assert not (checkout / ".git" / "MERGE_HEAD").exists()


@needs_docker
@pytest.mark.parametrize(
    ("name", "header", "value"),
    [
        ("CLAUDE_CODE_OAUTH_TOKEN", "authorization", f"Bearer {MADE_UP}"),
        ("ANTHROPIC_API_KEY", "x-api-key", MADE_UP),
    ],
)
def test_the_runs_own_sign_in_is_added_outside(
    tmp_path: Path, name: str, header: str, value: str
) -> None:
    """Either kind, and neither inside."""
    ask = """exec python -c "
import os,json,urllib.request as u
body=json.dumps({'model':'m','messages':[{'role':'user','content':'hi'}]}).encode()
url=os.environ['ANTHROPIC_BASE_URL']+'/v1/messages'
request=u.Request(url,body,{'content-type':'application/json'})
u.build_opener(u.ProxyHandler({})).open(request,timeout=30).read()
print(list(os.environ.values()))"
"""
    checkout = project(tmp_path, settings(pinned()))
    with service() as claude:
        claude.hold.set()
        boxed = step(checkout, script(tmp_path, ask), Reach(claude.address))
        output = boxed(["claude"], {"HARNESS_ROLE": "engineer", name: MADE_UP}, timeout_s=300)
        assert claude.got[0][1][header] == value
    assert output.stdout and MADE_UP not in output.stdout


@needs_docker
def test_a_container_that_died_stops_the_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing is taken back from it."""
    checkout, boxed = ready(tmp_path, committed("a"))
    before = git(checkout, "rev-parse", "HEAD")
    real = team_box.run_claude_process

    def dies(command: list[str], env: dict[str, str], **more: float | None) -> object:
        """Run Claude, then end its container."""
        said = real(command, env, **more)
        docker.remove(command[command.index("sh") - 1])
        return said

    monkeypatch.setattr(team_box, "run_claude_process", dies)
    with pytest.raises(BoxError, match="could no longer be used"):
        boxed(["claude"], ENV)
    assert git(checkout, "rev-parse", "HEAD") == before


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
    boxed = step(checkout, script(tmp_path, committed("a") + "sleep 600\n"))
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
    assert boxed(["claude"], ENV, timeout_s=15).timed_out
    assert names and not any(docker.state(name).running for name in names)
    assert not list(short.iterdir())
    assert git(checkout, "rev-parse", "HEAD") == before


@needs_docker
def test_a_new_branch_that_was_never_pushed_still_comes_back(tmp_path: Path) -> None:
    """A step that started on the default branch loses no commit."""
    checkout, boxed = ready(tmp_path, "git checkout -qb new-spec\n" + committed("s"))
    git(checkout, "checkout", "-q", "-b", "main", "origin/main")
    boxed(["claude"], ENV, timeout_s=300)
    assert git(checkout, "symbolic-ref", "--short", "HEAD") == "new-spec"
    assert git(checkout, "show", "HEAD:s") == "x"


@needs_docker
def test_work_that_cannot_be_taken_keeps_what_claude_said(tmp_path: Path) -> None:
    """The run's record needs it, whatever became of the commits."""
    undo = f"git reset -q --hard origin/main\n{committed('a')}echo said\n"
    _checkout, boxed = ready(tmp_path, undo)
    with pytest.raises(BoxError, match="does not build on") as stopped:
        boxed(["claude"], ENV, timeout_s=300)
    assert stopped.value.output and "said" in stopped.value.output.stdout


@needs_docker
def test_files_named_like_the_standard_library_do_not_matter(tmp_path: Path) -> None:
    """The harness's own programs inside take nothing from the project."""
    checkout, boxed = ready(tmp_path, committed("a"))
    for name in ("socket.py", "base64.py", "json.py"):
        commit(checkout, name, "raise SystemExit('the project's module')\n")
    boxed(["claude"], ENV, timeout_s=300)
    assert git(checkout, "show", "HEAD:a") == "x"


@needs_docker
def test_settings_of_the_branch_do_not_change_what_is_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The harness installs itself outside the container, away from the project's files."""
    checkout, boxed = ready(tmp_path, committed("a"))
    (checkout / "uv.toml").write_text('index-url = "http://127.0.0.1:9/simple"\n')
    monkeypatch.chdir(checkout)
    boxed(["claude"], ENV, timeout_s=300)


@needs_docker
def test_a_way_out_that_stops_ends_the_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing goes on working once the proxy is gone, and nothing is taken."""
    kill = """exec python -c "
import os, signal, time
for number in filter(str.isdigit, os.listdir('/proc')):
    try:
        said = open('/proc/' + number + '/cmdline', 'rb').read()
        if b'box_forward' in said and int(number) != os.getpid():
            os.kill(int(number), signal.SIGKILL)
    except OSError:
        pass
time.sleep(600)"
"""
    checkout, boxed = ready(tmp_path, committed("a") + kill)
    before = git(checkout, "rev-parse", "HEAD")
    monkeypatch.setattr(team_box, "WATCH_SECONDS", 1)
    with pytest.raises(BoxError, match="could no longer be used"):
        boxed(["claude"], ENV, timeout_s=300)
    assert git(checkout, "rev-parse", "HEAD") == before


@needs_docker
def test_a_deep_folder_left_by_the_team_does_not_lose_the_work(tmp_path: Path) -> None:
    """Clearing up never fails the step."""
    deep = 'cd "$(dirname "$VIDHI_GUARD_SIGN")"\n'
    deep += "i=0; while [ $i -lt 600 ]; do mkdir dddddddddd; cd dddddddddd; i=$((i+1)); done\n"
    checkout, boxed = ready(tmp_path, committed("a") + deep)
    boxed(["claude"], ENV, timeout_s=300)
    assert git(checkout, "show", "HEAD:a") == "x"


@needs_docker
def test_a_failed_install_says_what_it_printed_and_what_was_refused(tmp_path: Path) -> None:
    """The owner can tell why."""
    fetch = "curl -s https://example.com"
    install = f"{fetch}; echo could-not-build; exit 3"
    checkout = project(tmp_path, settings(pinned(), runner("tests/", "one", install=install)))
    boxed = step(checkout, probe(tmp_path))
    with pytest.raises(BoxError, match="could-not-build"):
        boxed(["claude"], ENV)
    assert any("example.com" in reason for reason in boxed.refused)


@needs_docker
def test_the_team_can_commit_when_the_run_names_nobody(tmp_path: Path) -> None:
    """Git needs a name, and the harness gives one."""
    checkout, boxed = ready(tmp_path, "echo x > a; git add a; git commit -qm a\n")
    boxed(["claude"], ENV, timeout_s=300)
    assert git(checkout, "show", "HEAD:a") == "x"


@needs_docker
def test_a_new_branch_the_team_left_behind_comes_back(tmp_path: Path) -> None:
    """Also when the team went back to the default branch afterwards."""
    body = "git checkout -qb new-spec\n" + committed("s") + "git checkout -q main\n"
    checkout, boxed = ready(tmp_path, body)
    git(checkout, "checkout", "-q", "-b", "main", "origin/main")
    boxed(["claude"], ENV, timeout_s=300)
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
        boxed(["claude"], ENV, timeout_s=300)


@needs_docker
def test_a_short_shortage_does_not_end_a_good_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One or two tries that fail are not the way out being gone."""
    checkout, boxed = ready(tmp_path, committed("a") + "sleep 5\n")
    tries: list[bool] = []

    def answers(box: team_box.TeamBox) -> bool:
        """Fail the first two tries only."""
        tries.append(len(tries) >= 2)
        return tries[-1]

    monkeypatch.setattr(team_box.TeamBox, "answers", answers)
    monkeypatch.setattr(team_box, "WATCH_SECONDS", 0.5)
    boxed(["claude"], ENV, timeout_s=300)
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
    monkeypatch.setattr(team_box, "WATCH_SECONDS", 1)
    boxed(["claude"], ENV, timeout_s=300)
    assert git(checkout, "show", "HEAD:a") == "x"


@needs_docker
def test_the_plugin_check_uses_the_box_and_touches_nothing(tmp_path: Path) -> None:
    """No install or services are needed for it, and no commit is taken back."""
    database = (
        f'[[runners.services]]\nname = "db"\nimage = "x@sha256:{"0" * 64}"\nready = ["true"]\n'
    )
    kind = runner("tests/", "one", install="exit 3", extra=database)
    checkout = project(tmp_path, settings(pinned(), kind))
    before = git(checkout, "rev-parse", "HEAD")
    boxed = step(checkout, script(tmp_path, committed("a") + 'echo "$HOME in box"\n'))
    assert "in box" in boxed.check(["claude"], ENV)
    assert git(checkout, "rev-parse", "HEAD") == before


@needs_docker
def test_a_file_the_harness_waits_for_comes_back(tmp_path: Path) -> None:
    """The interview's draft is written inside and read outside."""
    place = tmp_path / "drafts"
    place.mkdir()
    _, boxed = ready(tmp_path, f"echo the draft > {place}/draft.json\n")
    boxed.returns(place / "draft.json")
    boxed.check(["claude"], ENV)
    assert not (place / "draft.json").exists()
    boxed(["claude"], ENV, timeout_s=300)
    assert (place / "draft.json").read_text() == "the draft\n"


@needs_docker
@pytest.mark.parametrize("make", ["ln -s /etc/passwd", "mkfifo", "mkdir"])
def test_only_an_ordinary_file_is_brought_back(tmp_path: Path, make: str) -> None:
    """The team could put anything where the harness looks."""
    place = tmp_path / "drafts"
    place.mkdir()
    _, boxed = ready(tmp_path, f"{make} {place}/draft.json\n")
    boxed.returns(place / "draft.json")
    boxed(["claude"], ENV, timeout_s=300)
    assert not list(place.iterdir())


@needs_docker
def test_a_refused_website_is_named_when_the_step_fails(tmp_path: Path) -> None:
    """A failed install is often one website short."""
    fetch = "python -c 'import urllib.request as u; u.urlopen(\\\"https://example.com\\\")'"
    checkout = project(tmp_path, settings(pinned(), runner("tests/", "one", install=fetch)))
    with pytest.raises(BoxError, match=r"example\.com"):
        step(checkout, tmp_path / "claude")(["claude"], ENV)


def test_a_server_that_cannot_be_read_stops_the_step_plainly(tmp_path: Path) -> None:
    """The reason is given, not a trace of the program."""
    checkout = project(tmp_path, settings())
    git(checkout, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    with pytest.raises(BoxError, match=r"gone\.git"):
        step(checkout, tmp_path / "claude")(["claude"], ENV)


@needs_docker
def test_a_step_with_no_new_commit_leaves_the_checkout_as_it_was(tmp_path: Path) -> None:
    """A review reads the default branch's settings laid over the checkout; they must stay for
    the record made after the run."""
    checkout, boxed = ready(tmp_path, "true\n")
    git(checkout, "checkout", "-q", "--detach")
    (checkout / ".harness" / "project.toml").write_text("laid over", encoding="utf-8")
    boxed(["claude"], ENV, timeout_s=300)
    assert (checkout / ".harness" / "project.toml").read_text() == "laid over"


@needs_docker
def test_a_returned_file_that_is_too_large_is_left(tmp_path: Path) -> None:
    """The harness reads it whole."""
    place = tmp_path / "drafts"
    place.mkdir()
    _, boxed = ready(tmp_path, f"head -c 3000000 /dev/zero > {place}/draft.json\n")
    boxed.returns(place / "draft.json")
    boxed(["claude"], ENV, timeout_s=300)
    assert not list(place.iterdir())


def test_a_harness_that_cannot_be_installed_stops_the_step_plainly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a reason, not a trace of the program."""

    def fails(*_: object) -> None:
        raise InstallError("no python for this")

    monkeypatch.setattr(team_box, "install_harness", fails)
    checkout = project(tmp_path, settings(f"x@sha256:{'0' * 64}"))
    program = script(tmp_path, "true\n")
    with pytest.raises(BoxError, match="no python for this"):
        step(checkout, program)(["claude"], ENV)


@pytest.mark.skipif(sys.platform == "win32", reason="the container runs on Linux")
def test_no_container_service_says_where_to_run_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The message the owner was promised."""
    monkeypatch.setattr(team_box, "install_harness", lambda *_: None)
    monkeypatch.setattr(docker, "keep", lambda box: "")
    checkout = project(tmp_path, settings(f"x@sha256:{'0' * 64}"))
    program = script(tmp_path, "true\n")
    with pytest.raises(BoxError, match="Run it where Docker works"):
        step(checkout, program)(["claude"], ENV)
