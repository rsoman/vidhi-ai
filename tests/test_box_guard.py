"""The guard freezes the team's container while a file tool runs."""

import io
import itertools
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from vidhi.adapters import docker
from vidhi.adapters.freeze import Freeze
from vidhi.cli.hook import run_event
from vidhi.services import plan_lock
from vidhi.services.box_guard import BOX_VARIABLE, BoxSettings, save_box

from .conftest import write_settings

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the runner is Linux")


class Docker:
    """A stand-in for the container service: what was asked of it."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Stand in for freezing and releasing."""
        self.asked: list[str] = []
        self.works = True
        monkeypatch.setattr(docker, "pause", self.pause)
        monkeypatch.setattr(docker, "unpause", self.unpause)

    def pause(self, name: str, seconds: int) -> bool:
        """Note the freeze."""
        self.asked.append(f"pause {name}")
        return self.works

    def unpause(self, name: str, seconds: int) -> bool:
        """Note the release."""
        self.asked.append(f"unpause {name}")
        return self.works


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> Docker:
    """The stand-in container service."""
    return Docker(monkeypatch)


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A step's container folder, with the clone holding the example settings."""
    clone, folder = tmp_path / "clone", tmp_path / "box"
    for path in (clone / "src", tmp_path / "team", folder):
        path.mkdir(parents=True)
    write_settings(clone)
    (tmp_path / "key").write_text("made up")
    (tmp_path / "plugin").mkdir()
    (tmp_path / "plugin" / "rules.md").write_text("x")
    returned = tmp_path / "answer" / "draft.json"
    returned.parent.mkdir()
    settings = BoxSettings(
        "box1",
        clone,
        tmp_path / "team",
        tmp_path / "claude-temp",
        read_only=(tmp_path / "plugin",),
        returned=(returned,),
    )
    save_box(folder, settings)
    monkeypatch.setenv(BOX_VARIABLE, str(folder))
    return folder


def event(box: Path, name: str, **given: object) -> tuple[int, str, str]:
    """Run one hook event of an engineer's run."""
    clone = box.parent / "clone"
    out, err = io.StringIO(), io.StringIO()
    text = json.dumps({"hook_event_name": name, **given})
    code = run_event(
        io.StringIO(text), out, err, role="engineer", project_dir=clone, rules_dir=None
    )
    return code, out.getvalue(), err.getvalue()


def before(box: Path, call: str, tool: str = "Read", **given: object) -> tuple[int, str, str]:
    """The event before a tool runs; by default a read of a file in the clone."""
    given = given or {"file_path": str(box.parent / "clone" / "src" / "a")}
    return event(box, "PreToolUse", tool_name=tool, tool_use_id=call, tool_input=given)


def after(box: Path, call: str, name: str = "PostToolUse") -> tuple[int, str, str]:
    """The event after a tool ran."""
    return event(box, name, tool_name="Read", tool_use_id=call, tool_input={})


@pytest.mark.AC13
@pytest.mark.parametrize("ended", ["PostToolUse", "PostToolUseFailure"])
def test_the_container_is_frozen_while_the_tool_runs(
    box: Path, service: Docker, ended: str
) -> None:
    """Frozen before the check and released after the tool, which may also have failed."""
    code, out, _ = before(box, "c1")
    assert code == 0
    assert '"allow"' in out
    assert service.asked == ["pause box1"]
    code, out, _ = after(box, "c1", ended)
    assert (code, out) == (0, "")
    assert service.asked == ["pause box1", "unpause box1"]


@pytest.mark.AC13
def test_tools_side_by_side_release_it_after_the_last(box: Path, service: Docker) -> None:
    """One freeze for all of them."""
    before(box, "c1")
    before(box, "c2")
    after(box, "c1")
    assert service.asked == ["pause box1"]
    after(box, "c2")
    assert service.asked == ["pause box1", "unpause box1"]


@pytest.mark.AC13
def test_a_refused_call_releases_it_at_once(box: Path, service: Docker) -> None:
    """No event follows a refusal, and a command in the same batch would wait for ever."""
    code, _, why = before(box, "c1", file_path=str(box.parent / "key"))
    assert code == 2
    assert "key" in why
    assert service.asked == ["pause box1", "unpause box1"]
    assert str(box.parent / "key") in (box / "refused").read_text()


@pytest.mark.AC13
def test_a_refusal_beside_a_running_tool_keeps_it_frozen(box: Path, service: Docker) -> None:
    """The other tool still needs it."""
    before(box, "c1")
    before(box, "c2", file_path=str(box.parent / "key"))
    assert service.asked == ["pause box1"]
    after(box, "c1")
    assert service.asked == ["pause box1", "unpause box1"]


@pytest.mark.AC13
def test_a_call_the_role_rules_refuse_releases_it_too(box: Path, service: Docker) -> None:
    """Also when the place is fine."""
    clone = box.parent / "clone"
    code, _, _ = before(box, "c1", "Write", file_path=str(clone / ".harness" / "x"), content="")
    assert code == 2
    assert service.asked == ["pause box1", "unpause box1"]


@pytest.mark.AC13
def test_the_end_of_a_batch_releases_what_is_left(box: Path, service: Docker) -> None:
    """A call that ended with no event of its own, but never a call of another helper's batch."""
    before(box, "c1")
    before(box, "other")
    event(box, "PostToolBatch", tool_calls=[{"tool_use_id": "c1"}])
    assert service.asked == ["pause box1"]
    event(box, "PostToolBatch", tool_calls=[{"tool_use_id": "other"}])
    assert service.asked == ["pause box1", "unpause box1"]


@pytest.mark.AC13
def test_only_the_saved_output_of_this_session_is_readable(
    box: Path, service: Docker, tmp_path: Path
) -> None:
    """Task output and tool results, not the transcript, other sessions or the rest."""
    records = tmp_path / "home" / "projects" / "slug"
    tasks = tmp_path / "claude-temp" / f"claude-{os.getuid()}" / "slug" / "s1" / "tasks"
    readable = [records / "s1" / "tool-results" / "a.txt", tasks / "b.output"]
    refused = [
        records / "s1.jsonl",
        records / "s2" / "tool-results" / "a.txt",
        tasks.parent.parent / "s2" / "tasks" / "b.output",
        tmp_path / "claude-temp" / "other",
    ]
    for number, (path, code) in enumerate(
        [(path, 0) for path in readable] + [(path, 2) for path in refused]
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")
        for tool, key, expected in (("Read", "file_path", code), ("Write", "file_path", 2)):
            got, _, why = event(
                box,
                "PreToolUse",
                tool_name=tool,
                tool_use_id=f"c{number}{tool}",
                tool_input={key: str(path)},
                session_id="s1",
                transcript_path=str(records / "s1.jsonl"),
            )
            assert got == expected, (tool, path, why)


@pytest.mark.AC13
@pytest.mark.parametrize("session", ["..", "a/b", "", None])
def test_a_strange_session_name_opens_no_folder(
    box: Path, service: Docker, tmp_path: Path, session: str | None
) -> None:
    """The name builds a path, so only a plain name is used."""
    path = tmp_path / "home" / "tool-results" / "a.txt"
    path.parent.mkdir(parents=True)
    path.write_text("x")
    got, _, _ = event(
        box,
        "PreToolUse",
        tool_name="Read",
        tool_use_id="c1",
        tool_input={"file_path": str(path)},
        session_id=session,
        transcript_path=str(tmp_path / "home" / "slug" / "s.jsonl"),
    )
    assert got == 2


@pytest.mark.AC1
def test_a_command_does_not_freeze_it(box: Path, service: Docker) -> None:
    """It has to run in it."""
    assert before(box, "c1", "Bash", command="ls")[0] == 0
    assert service.asked == []


@pytest.mark.AC10
def test_a_container_that_cannot_be_frozen_refuses_the_call_and_every_later_one(
    box: Path, service: Docker
) -> None:
    """No file tool runs unfrozen, and the step is to end."""
    service.works = False
    code, _, why = before(box, "c1")
    assert code == 2
    assert "container" in why
    assert (box / "broken").is_file()
    service.works = True
    for tool, given in (("Read", {}), ("Bash", {"command": "ls"}), ("Skill", {"skill": "x"})):
        assert before(box, "c2", tool, **given)[0] == 2, tool


@pytest.mark.AC10
def test_an_unreadable_box_folder_refuses(box: Path, service: Docker) -> None:
    """A guard that cannot tell where it is does not let a call pass."""
    (box / "box.json").write_text("not json")
    assert before(box, "c1")[0] == 2


@pytest.mark.AC10
@pytest.mark.parametrize("text", [None, "{}", "[]"])
def test_a_box_folder_without_its_description_refuses(
    box: Path, service: Docker, text: str | None
) -> None:
    """A named folder that does not describe a container is not "no container"."""
    (box / "box.json").unlink()
    if text:
        (box / "box.json").write_text(text)
    for tool, given in (("Read", {}), ("Bash", {"command": "ls"})):
        assert before(box, "c1", tool, **given)[0] == 2, tool
    assert (box / "broken").is_file()


@pytest.mark.AC10
def test_a_container_that_cannot_be_released_ends_the_step(box: Path, service: Docker) -> None:
    """It stays frozen, so every later call is refused."""
    before(box, "c1")
    service.works = False
    after(box, "c1")
    assert (box / "broken").is_file()
    service.works = True
    assert before(box, "c2")[0] == 2


@pytest.mark.AC10
def test_a_failed_freeze_is_not_counted_as_held(tmp_path: Path, service: Docker) -> None:
    """So the next call does not take the container for frozen."""
    service.works = False
    freeze = Freeze(tmp_path, "box1")
    assert not freeze.hold("c1")
    assert not freeze.held()


@pytest.mark.AC13
def test_nothing_held_means_nothing_to_release(box: Path, service: Docker) -> None:
    """After a command, an unknown call or a batch of commands."""
    event(box, "PostToolUse", tool_name="Bash", tool_use_id="b1", tool_input={})
    event(box, "PostToolBatch", tool_calls=[{"tool_use_id": "b1"}, {"tool_use_id": "b2"}])
    assert service.asked == []


@pytest.mark.AC13
def test_a_call_with_no_id_is_refused_and_leaves_nothing_frozen(box: Path, service: Docker) -> None:
    """Nothing could release it later."""
    path = str(box.parent / "clone" / "src" / "a")
    code, _, _ = event(box, "PreToolUse", tool_name="Read", tool_input={"file_path": path})
    assert code == 2
    assert service.asked == []


@pytest.mark.AC13
def test_a_guard_that_fails_half_way_releases_it(
    box: Path, service: Docker, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A crash must not leave the container frozen."""

    def crash(*_: object, **__: object) -> None:
        """Fail like a bug would."""
        raise RuntimeError("boom")

    monkeypatch.setattr("vidhi.cli.hook.decide", crash)
    code, out, why = before(box, "c1")
    assert (code, out) == (2, "")
    assert "boom" in why
    assert service.asked == ["pause box1", "unpause box1"]
    assert (box / "broken").is_file()


@pytest.mark.AC13
def test_a_link_to_a_secret_file_is_refused(box: Path, service: Docker) -> None:
    """The secret rules also look at where the path ends."""
    clone = box.parent / "clone"
    (clone / ".env").write_text("made up")
    (clone / "notes").symlink_to(".env")
    for call, (tool, key, name) in enumerate(
        [("Read", "file_path", ".env"), ("Read", "file_path", "notes"), ("Grep", "path", "notes")]
    ):
        assert before(box, f"c{call}", tool, **{key: str(clone / name)})[0] == 2, name
    assert service.asked.count("unpause box1") == 3


@pytest.mark.AC13
def test_the_read_only_and_returned_places_reach_the_guard(box: Path, service: Docker) -> None:
    """What the harness describes is what the guard allows."""
    root = box.parent
    assert before(box, "c1", file_path=str(root / "plugin" / "rules.md"))[0] == 0
    draft = str(root / "answer" / "draft.json")
    code, _, why = before(box, "c2", "Write", file_path=draft, content="{}")
    assert code == 0, why


@pytest.mark.AC13
def test_a_run_with_no_container_is_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, service: Docker
) -> None:
    """The owner's computer, and every run until the switch-on."""
    monkeypatch.delenv(BOX_VARIABLE, raising=False)
    (tmp_path / "clone").mkdir()
    write_settings(tmp_path / "clone")
    folder = tmp_path / "box"
    assert before(folder, "c1", file_path="/etc/hostname")[0] == 0
    assert after(folder, "c1")[:2] == (0, "")
    assert event(folder, "PostToolBatch", tool_calls=[])[:2] == (0, "")
    assert service.asked == []


@pytest.mark.AC13
def test_freezing_from_several_processes_at_once_keeps_count(tmp_path: Path) -> None:
    """Hooks of calls side by side are processes of their own."""
    log = tmp_path / "log"
    program = (
        "import sys, time\n"
        "from pathlib import Path\n"
        "from vidhi.adapters import docker\n"
        "from vidhi.adapters.freeze import Freeze\n"
        "def note(word):\n"
        "    def act(name, seconds):\n"
        "        time.sleep(0.05)\n"
        "        with open(sys.argv[2], 'a') as file: file.write(word + '\\n')\n"
        "        return True\n"
        "    return act\n"
        "docker.pause, docker.unpause = note('pause'), note('unpause')\n"
        "freeze = Freeze(Path(sys.argv[1]), 'box1')\n"
        "assert freeze.hold(sys.argv[3])\n"
        "assert Path(sys.argv[2]).read_text().split()[-1] == 'pause'\n"
        "time.sleep(0.5)\n"
        "freeze.release([sys.argv[3]])\n"
    )
    runs = [
        subprocess.Popen([sys.executable, "-c", program, str(tmp_path), str(log), f"c{n}"])
        for n in range(8)
    ]
    assert [run.wait(60) for run in runs] == [0] * 8
    words = log.read_text().split()
    assert words[0] == "pause"
    assert words[-1] == "unpause"
    assert all(a != b for a, b in itertools.pairwise(words)), words


@pytest.mark.AC13
def test_the_age_of_the_oldest_freeze(tmp_path: Path, service: Docker) -> None:
    """The harness ends a step whose freeze outlasts any file tool."""
    freeze = Freeze(tmp_path, "box1")
    assert not freeze.held()
    assert freeze.age() == 0
    freeze.hold("c1")
    time.sleep(0.2)
    freeze.hold("c2")
    assert freeze.held()
    assert freeze.age() >= 0.15
    freeze.release_all()
    assert not freeze.held()
    assert service.asked == ["pause box1", "unpause box1"]


needs_docker = pytest.mark.skipif(
    not os.environ.get("CI") and not docker.available(), reason="needs Docker"
)


@needs_docker
@pytest.mark.AC13
def test_a_frozen_container_really_stops(tmp_path: Path) -> None:
    """A command in it cannot change the shared folder while it is frozen."""
    assert docker.fetch("python:3.12")
    loop = "while :; do date +%s%N > n; mv n t; sleep 0.01; done"
    command = ["docker", "run", "-d", "--network", "none", "--user", f"{os.getuid()}:{os.getgid()}"]
    command += ["-v", f"{tmp_path}:/w", "-w", "/w", "python:3.12", "sh", "-c", loop]
    name = subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()
    try:
        freeze = Freeze(tmp_path / "state", name)
        (tmp_path / "state").mkdir()
        deadline = time.monotonic() + 60
        while not (tmp_path / "t").exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert freeze.hold("c1")
        first = (tmp_path / "t").read_text()
        time.sleep(0.5)
        assert (tmp_path / "t").read_text() == first
        freeze.release(["c1"])
        time.sleep(0.5)
        assert (tmp_path / "t").read_text() != first
    finally:
        docker.remove(name)


@pytest.mark.AC10
def test_a_hook_cut_off_while_freezing_can_still_be_released(
    tmp_path: Path, service: Docker, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The container may be frozen already, so the call stays listed."""

    def cut_off(name: str, seconds: int) -> bool:
        """Freeze, then die."""
        service.pause(name, seconds)
        raise KeyboardInterrupt

    monkeypatch.setattr(docker, "pause", cut_off)
    freeze = Freeze(tmp_path, "box1")
    with pytest.raises(KeyboardInterrupt):
        freeze.hold("c1")
    assert freeze.held()
    assert freeze.release_all()
    assert service.asked[-1] == "unpause box1"


@pytest.mark.AC10
def test_a_hook_cut_off_while_releasing_can_still_be_released(
    tmp_path: Path, service: Docker, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The call stays listed until the container really runs."""

    def cut_off(name: str, seconds: int) -> bool:
        """Die before the release."""
        raise KeyboardInterrupt

    freeze = Freeze(tmp_path, "box1")
    freeze.hold("c1")
    monkeypatch.setattr(docker, "unpause", cut_off)
    with pytest.raises(KeyboardInterrupt):
        freeze.release(["c1"])
    assert freeze.held()
    monkeypatch.setattr(docker, "unpause", service.unpause)
    assert freeze.release_all()
    assert service.asked[-1] == "unpause box1"


@pytest.mark.AC10
def test_the_harness_releases_even_with_nothing_listed(tmp_path: Path, service: Docker) -> None:
    """Before it needs the container itself, it does not trust the list."""
    assert Freeze(tmp_path, "box1").release_all()
    assert service.asked == ["unpause box1"]


@pytest.mark.AC10
@pytest.mark.parametrize("event_name", ["PreToolUse", "PostToolUse"])
def test_a_list_that_cannot_be_read_ends_the_step(
    box: Path, service: Docker, event_name: str
) -> None:
    """The guard no longer knows whether the container is frozen."""
    (box / "freeze.json").write_text("not json")
    code, out, _ = event(
        box,
        event_name,
        tool_name="Read",
        tool_use_id="c1",
        tool_input={"file_path": str(box.parent / "clone" / "src" / "a")},
    )
    assert '"allow"' not in out
    assert code == (2 if event_name == "PreToolUse" else 0)
    assert (box / "broken").is_file()


@pytest.mark.AC10
def test_a_record_that_cannot_be_written_still_releases(box: Path, service: Docker) -> None:
    """The release comes first."""
    (box / "refused").mkdir()
    assert before(box, "c1", file_path=str(box.parent / "key"))[0] == 2
    assert service.asked == ["pause box1", "unpause box1"]


def test_the_guard_runs_no_git_on_the_clone(
    box: Path, service: Docker, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The team writes the clone's Git settings. A plain push goes nowhere from the container."""
    ran: list[tuple[object, ...]] = []
    monkeypatch.setattr(plan_lock, "run_git", lambda *words, **more: ran.append(words) or "")
    monkeypatch.setenv("VIDHI_APPROVED_PLAN", "a" * 40)
    code, _, why = before(box, "c1", "Bash", command="git push origin HEAD")
    assert (code, ran) == (0, []), why


@pytest.fixture
def own_temporary_folder(box: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The hook runs with Claude Code's own temporary folder, as in a real step."""
    monkeypatch.setattr(tempfile, "tempdir", str(box.parent / "claude-temp"))


@pytest.mark.AC13
@pytest.mark.usefixtures("own_temporary_folder", "service")
@pytest.mark.parametrize("place", ["team/note.txt", "answer/draft.json"])
def test_the_roles_rules_let_a_step_write_its_temporary_and_awaited_files(
    box: Path, place: str
) -> None:
    """The team is told to use the one, and the harness waits for the other."""
    code, _, why = before(box, "c1", "Write", file_path=str(box.parent / place))
    assert code == 0, why


@pytest.mark.AC13
@pytest.mark.usefixtures("own_temporary_folder", "service")
def test_a_secret_file_in_the_temporary_folder_is_still_not_read(box: Path) -> None:
    """The rules for reading secret files stay on top."""
    code, _, why = before(box, "c1", file_path=str(box.parent / "team" / ".env"))
    assert code == 2
    assert "secret" in why
