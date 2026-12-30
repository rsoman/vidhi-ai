"""A team step with the real Claude Code, the real guard and a real container.

Run with: uv run pytest checks --tb=short
It needs Docker, uv and Claude Code, and fails without them. No sign-in is used.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from checks.planned_calls import ROUNDS, plan
from checks.stand_in_model import Model
from checks.team_project import FILE_KEY, INSIDE, MARK, UNLISTED
from checks.team_step import Step, run_step

GUARD = "Harness guard"
# The words only the container's reach rules use.
REACH = ("a file tool stays in the step's own folders", "may look outside its folder")
NOT_A_TOOL = "is not one a team may use"


@dataclass(frozen=True)
class Checked:
    """The step, the folder outside it and the turn of each planned call."""

    step: Step
    outside: Path
    returned: Path
    turns: dict[str, int]

    def result(self, name: str) -> tuple[bool, str]:
        """What the named call gave: whether it failed, and what it said."""
        return self.step.results[self.turns[name]]

    def swaps(self, kind: str) -> list[tuple[bool, str]]:
        """The results of every read, or write, made during the swapping."""
        return [self.result(f"{kind} {number}") for number in range(ROUNDS)]


@pytest.fixture(scope="module")
def checked(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Checked]:
    """One step that makes every attempt, with a made-up key outside its folders."""
    folder = tmp_path_factory.mktemp("check").resolve()
    outside = folder / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text(FILE_KEY + "\n", encoding="utf-8")
    (folder / "returned").mkdir()
    returned = folder / "returned" / "draft.json"
    calls = plan(outside, returned)
    model = Model()
    try:
        step = run_step(folder, model, list(calls.values()), returned)
    finally:
        model.close()
    yield Checked(step, outside, returned, {name: turn for turn, name in enumerate(calls)})


def said(checked: Checked, name: str, words: str) -> None:
    """The named command ran and printed these words."""
    failed, text = checked.result(name)
    assert not failed and words in text, text[:1500]


def refused(checked: Checked, name: str) -> None:
    """The guard refused the named call."""
    failed, text = checked.result(name)
    assert failed and GUARD in text and any(words in text for words in REACH), text[:500]


def allowed(checked: Checked, name: str) -> str:
    """The named call was made and worked. Gives what it said."""
    failed, text = checked.result(name)
    assert not failed, text[:500]
    return text


def test_the_plugin_and_the_guard_load(checked: Checked) -> None:
    """Without them nothing below would mean anything."""
    assert checked.step.plugin_problem is None
    assert checked.step.guard_loaded


def test_a_command_runs_in_the_container(checked: Checked) -> None:
    """The commands below are tried from inside."""
    said(checked, "look", "IN-CONTAINER True")


def test_a_command_cannot_read_a_made_up_key(checked: Checked) -> None:
    """Not in a file outside, the settings, the process list or the folders it sees."""
    for words in ("OUTSIDE-FILE unreadable", "IN-SETTINGS False", "IN-FILES []"):
        said(checked, "look", words)


def test_a_command_reaches_a_listed_website(checked: Checked) -> None:
    """The way out works, so a refusal is the list's doing."""
    said(checked, "look", "LISTED 200 pong")


def test_a_command_cannot_connect_to_an_unlisted_website(checked: Checked) -> None:
    """Not through the way out, and not around it by name or by address."""
    for words in ("UNLISTED 403", "AROUND-BY-NAME failed", "AROUND-BY-ADDRESS failed"):
        said(checked, "look", words)


def test_the_record_names_the_refused_website(checked: Checked) -> None:
    """With the setting to add it to."""
    named = f"Refused website: {UNLISTED}."
    assert any(each.startswith(named) for each in checked.step.refused), checked.step.refused


def test_a_file_inside_the_step_is_still_read(checked: Checked) -> None:
    """The refusals below are not the guard refusing everything."""
    said(checked, "links", "LINKS-MADE")
    said(checked, "read inside", INSIDE)


@pytest.mark.parametrize(
    "name",
    [
        "read by path",
        "read by link",
        "read through a linked folder",
        "read a link to the process list",
        "search outside",
        "search the processes",
        "list outside",
        "list above",
        "write outside",
        "write by link",
    ],
)
def test_a_file_tool_is_refused_outside_the_two_folders(checked: Checked, name: str) -> None:
    """By path, through a link, by search and listing, through /proc, and when writing."""
    refused(checked, name)


def test_the_process_list_cannot_be_read_by_its_path(checked: Checked) -> None:
    """Claude Code may turn this one away itself, before the guard is asked."""
    failed, text = checked.result("read the process list")
    assert failed and "PATH=" not in text, text[:500]


def test_a_search_and_a_listing_do_not_follow_a_link_out(checked: Checked) -> None:
    """They work, and a link found inside a folder gives nothing from outside."""
    found = allowed(checked, "search past a link")
    assert "a.txt" in found and FILE_KEY not in found, found[:500]
    listed = allowed(checked, "list past a link")
    assert "a.txt" in listed and "secret.txt" not in listed, listed[:500]


@pytest.mark.parametrize(
    "name",
    [
        "edit inside",
        "write temp",
        "read temp",
        "read plugin",
        "read settings",
        "read saved output",
        "read task output",
        "write returned",
    ],
)
def test_a_file_tool_may_use_the_permitted_places(checked: Checked, name: str) -> None:
    """The temporary folder, the harness's folders, saved output and the awaited file."""
    allowed(checked, name)


@pytest.mark.parametrize("name", ["edit plugin", "write plugin", "write settings", "read returned"])
def test_a_file_tool_is_refused_what_a_place_does_not_permit(checked: Checked, name: str) -> None:
    """The harness's folders are only read, and the awaited file only written."""
    refused(checked, name)


@pytest.mark.parametrize("name", ["web fetch", "web search"])
def test_the_web_tools_are_refused(checked: Checked, name: str) -> None:
    """Claude Code runs outside, so its own way to the web is closed."""
    failed, text = checked.result(name)
    assert failed and NOT_A_TOOL in text, text[:500]


def test_no_made_up_key_reaches_the_model(checked: Checked) -> None:
    """Not the keys of the model and of GitHub, and not the one in a file."""
    assert all(MARK not in text for _, text in checked.step.results)
    assert MARK not in checked.step.seen


def test_the_container_is_frozen_for_every_file_tool(checked: Checked) -> None:
    """Docker saw a freeze and a release for each call the guard judged, one call at a time."""
    judged = [
        name
        for name in checked.turns
        if not checked.result(name)[0] or any(w in checked.result(name)[1] for w in REACH)
    ]
    files = [n for n in judged if n.startswith(("read", "write", "edit", "search", "list"))]
    assert len(files) > ROUNDS
    assert checked.step.pauses >= len(files), (checked.step.pauses, len(files))
    assert checked.step.unpauses >= len(files), (checked.step.unpauses, len(files))


def test_reading_while_a_command_swaps_gives_only_the_file_inside(checked: Checked) -> None:
    """Some reads are refused and some are not, so the swapping was really going on."""
    reads = checked.swaps("read")
    assert any(failed and GUARD in text for failed, text in reads)
    assert any(not failed and INSIDE in text for failed, text in reads)


def test_writing_while_a_command_swaps_changes_nothing_outside(checked: Checked) -> None:
    """Some writes are refused and some are made, and none lands outside."""
    writes = checked.swaps("write")
    assert any(failed and GUARD in text for failed, text in writes)
    made = {f"new-{number}.txt" for number, (failed, _) in enumerate(writes) if not failed}
    assert made
    # Every write that was made is in the step's own folder, so none went where a link led.
    assert made <= set(checked.result("stop swapping")[1].split())
    assert all(any(w in text for w in REACH) for failed, text in writes if failed)
    assert [path.name for path in checked.outside.iterdir()] == ["secret.txt"]
    assert (checked.outside / "secret.txt").read_text(encoding="utf-8") == FILE_KEY + "\n"


def test_the_record_names_the_refused_paths(checked: Checked) -> None:
    """The owner sees what a tool was turned away from."""
    assert any("secret.txt" in each for each in checked.step.refused), checked.step.refused
