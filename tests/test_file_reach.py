"""Where a team's file tools may go while its commands run in a container ."""

import os
import sys
from pathlib import Path
from typing import Any

import pytest

from vidhi.core.file_reach import Places, reach_refusal

pytestmark = [
    pytest.mark.AC13,
    pytest.mark.skipif(sys.platform == "win32", reason="the runner is Linux"),
]


@pytest.fixture
def places(tmp_path: Path) -> Places:
    """A clone, the team's temporary folder, a read-only folder, a returned file and an outside."""
    for name in ("clone/src", "team", "plugin", "answer", "outside"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "outside" / "key").write_text("made up")
    (tmp_path / "clone" / "src" / "a.py").write_text("x")
    return Places(
        clone=tmp_path / "clone",
        temp=tmp_path / "team",
        read_only=(tmp_path / "plugin",),
        returned=(tmp_path / "answer" / "draft.json",),
    )


def refused(places: Places, tool: str, **given: Any) -> bool:
    """Whether the call is refused. cwd, when given, is the folder Claude Code is in."""
    cwd = given.pop("cwd", places.clone)
    return reach_refusal(tool, given, places, cwd) is not None


@pytest.mark.parametrize(
    ("tool", "key", "path", "allowed"),
    [
        ("Read", "file_path", "clone/src/a.py", True),
        ("Read", "file_path", "team/note", True),
        ("Read", "file_path", "plugin/rules.md", True),
        ("Read", "file_path", "outside/key", False),
        ("Read", "file_path", "answer/draft.json", False),
        ("Write", "file_path", "clone/src/b.py", True),
        ("Write", "file_path", "team/note", True),
        ("Write", "file_path", "answer/draft.json", True),
        ("Write", "file_path", "answer/other.json", False),
        ("Write", "file_path", "plugin/rules.md", False),
        ("Edit", "file_path", "outside/key", False),
        ("NotebookEdit", "notebook_path", "outside/n.ipynb", False),
        ("NotebookRead", "notebook_path", "outside/n.ipynb", False),
        ("Grep", "path", "outside", False),
        ("Glob", "path", "outside", False),
        ("Grep", "path", "clone/src", True),
    ],
)
def test_each_place(places: Places, tool: str, key: str, path: str, allowed: bool) -> None:
    """The plan's table of places."""
    full = places.clone.parent / path
    assert refused(places, tool, **{key: str(full)}) is not allowed


@pytest.mark.parametrize(
    "path", ["../outside/key", "src/../../outside/key", "~/.claude.json", "/proc/self/environ"]
)
def test_a_way_out_by_name_is_refused(places: Places, path: str) -> None:
    """A path is judged by where it ends, from the clone."""
    assert refused(places, "Read", file_path=path)


def test_a_link_is_followed(places: Places) -> None:
    """To a file, through a folder, and in the middle of a chain."""
    outside = places.clone.parent / "outside"
    (places.clone / "to_file").symlink_to(outside / "key")
    (places.clone / "to_folder").symlink_to(outside)
    (places.temp / "chain").symlink_to(places.clone / "to_file")
    for path in (
        places.clone / "to_file",
        places.clone / "to_folder" / "key",
        places.temp / "chain",
    ):
        assert refused(places, "Read", file_path=str(path)), path
        assert refused(places, "Write", file_path=str(path)), path
    assert refused(places, "Grep", path=str(places.clone / "to_folder"), pattern="x")
    (places.clone / "inside").symlink_to("src/a.py")
    assert not refused(places, "Read", file_path=str(places.clone / "inside"))


def test_a_link_through_the_process_folder_is_refused_wherever_it_ends(places: Places) -> None:
    """There "self" is another process to the guard than to the tool."""
    here = places.clone / "src"
    previous = Path.cwd()
    os.chdir(here)
    try:
        (places.clone / "trick").symlink_to("/proc/self/cwd/a.py")
        assert refused(places, "Read", file_path=str(places.clone / "trick"))
    finally:
        os.chdir(previous)


def test_links_that_go_round_are_refused(places: Places) -> None:
    """They name no place."""
    (places.clone / "one").symlink_to("two")
    (places.clone / "two").symlink_to("one")
    assert refused(places, "Read", file_path=str(places.clone / "one"))


@pytest.mark.parametrize(("tool", "key"), [("Glob", "pattern"), ("Grep", "glob")])
@pytest.mark.parametrize(
    "pattern", ["../**", "src/../../*", "/etc/*", "~/*", "{..,src}/*", "{src,/etc}/*"]
)
def test_a_search_pattern_may_not_leave_its_folder(
    places: Places, tool: str, key: str, pattern: str
) -> None:
    """The folder that is checked has to be the folder that is searched."""
    assert refused(places, tool, **{key: pattern})


def test_an_ordinary_search_is_allowed(places: Places) -> None:
    """With no folder named it searches the clone."""
    assert not refused(places, "Glob", pattern="**/*.{py,md}")
    assert not refused(places, "Grep", pattern="/etc/passwd", glob="*.py")


@pytest.mark.parametrize(
    "tool",
    ["Bash", "Monitor", "Skill", "Agent", "Task", "TaskStop", "TodoWrite", "ToolSearch"],
)
def test_a_tool_that_touches_no_file_itself_is_allowed(places: Places, tool: str) -> None:
    """Commands go through the wrapper."""
    assert not refused(places, tool)


@pytest.mark.parametrize(
    "tool", ["WebFetch", "WebSearch", "Workflow", "EnterWorktree", "mcp__x__y", "NewThing"]
)
def test_a_tool_not_named_is_refused(places: Places, tool: str) -> None:
    """The guard does not know what it would do."""
    assert refused(places, tool)


@pytest.mark.parametrize("tool", ["Agent", "Task"])
def test_a_helper_in_its_own_worktree_is_refused(places: Places, tool: str) -> None:
    """It would have Git work outside."""
    assert refused(places, tool, isolation="worktree")


@pytest.mark.parametrize("value", [None, 3, ["x"]])
def test_a_file_call_with_no_usable_path_is_refused(places: Places, value: object) -> None:
    """When in doubt."""
    assert refused(places, "Read", file_path=value)


@pytest.mark.parametrize(
    ("folder", "path"),
    [("clone", "../clone2/key"), ("team", "../team-x/key"), ("plugin", "../plugin_old/x")],
)
def test_a_folder_with_a_longer_name_is_another_folder(
    places: Places, folder: str, path: str
) -> None:
    """Names are compared part by part."""
    assert refused(places, "Read", file_path=str(places.clone.parent / folder / path))


def test_a_step_back_after_a_link_is_judged_both_ways(places: Places) -> None:
    """The system follows the link first; the tool may drop the two names first."""
    outside = places.clone.parent / "outside"
    (outside / "sub").mkdir()
    (places.clone / "l").symlink_to(outside / "sub")
    assert refused(places, "Read", file_path=f"{places.clone}/l/../key")
    (places.clone / "x" / "y" / "z").mkdir(parents=True)
    (places.clone / "a").symlink_to("x/y/z")
    assert refused(places, "Read", file_path=f"{places.clone}/a/../../../outside/key")


@pytest.mark.parametrize("path", [" ~/.claude.json", " /proc/self/environ "])
def test_spaces_around_a_path_do_not_hide_it(places: Places, path: str) -> None:
    """A tool may trim them."""
    assert refused(places, "Read", file_path=path)


def test_a_name_that_ends_in_a_space_is_judged_as_it_is_too(places: Places) -> None:
    """A tool may also not trim them."""
    (places.clone / "name ").symlink_to(places.clone.parent / "outside" / "key")
    assert refused(places, "Read", file_path=f"{places.clone}/name ")


def test_a_path_and_a_search_start_from_the_folder_claude_is_in(places: Places) -> None:
    """A command can change that folder."""
    outside = places.clone.parent / "outside"
    assert refused(places, "Read", cwd=outside, file_path="key")
    assert refused(places, "Glob", cwd=outside, pattern="*")
    assert refused(places, "Grep", cwd=outside, pattern="x")
    assert not refused(places, "Read", cwd=places.clone / "src", file_path="a.py")


@pytest.mark.parametrize(("tool", "key"), [("Glob", "pattern"), ("Grep", "glob")])
@pytest.mark.parametrize(
    "pattern",
    [".{.,}/*", "{.,x}{.,y}/*", "{..}/*", "\\.\\./*", "*.py /etc/*", "*.py,../**", "x{a,b}" * 12],
)
def test_a_pattern_cannot_hide_a_way_out(places: Places, tool: str, key: str, pattern: str) -> None:
    """Also with braces, backslashes or a second pattern, or with too many to check."""
    assert refused(places, tool, **{key: pattern})


def test_a_watch_of_an_address_is_refused(places: Places) -> None:
    """It would reach out past the wrapper."""
    assert refused(places, "Monitor", ws={"url": "wss://example.com"})
    assert refused(places, "Agent", isolation="remote")


@pytest.mark.parametrize("tool", ["Edit", "MultiEdit", "NotebookEdit"])
def test_every_way_of_changing_is_refused_in_a_read_only_place(places: Places, tool: str) -> None:
    """Not only a whole-file write."""
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    assert refused(places, tool, **{key: str(places.clone.parent / "plugin" / "x")})


@pytest.mark.parametrize("path", ["a\0b", "x" * 5000])
def test_a_path_the_system_cannot_use_is_refused(places: Places, path: str) -> None:
    """Refused, not a crash."""
    assert refused(places, "Read", file_path=path)


@pytest.mark.parametrize(
    "path",
    ["\ufeff/etc/hostname", "\u00a0~/x", "src/a.py ", "~systemd-network/link", "~/x", "~"],
)
@pytest.mark.parametrize(("tool", "key"), [("Read", "file_path"), ("Grep", "path")])
def test_a_path_a_tool_could_rewrite_is_refused(
    places: Places, tool: str, key: str, path: str
) -> None:
    """A tool trims unseen characters and reads ~ in its own way, so neither is taken."""
    assert refused(places, tool, **{key: path})


def test_an_unseen_character_does_not_hide_a_pattern(places: Places) -> None:
    """It is dropped before the pattern is judged."""
    assert refused(places, "Grep", glob="\ufeff/etc/*")
