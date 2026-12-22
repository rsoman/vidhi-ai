"""Describing an existing project in the owner's terminal (spec 036, plan 036).

The onboard step opens Claude Code in the owner's terminal, like the issue interview. These tests
check the command it builds, its checks before Claude Code starts, how the setup command names it,
and the words of the skill that holds the step's rules. Whether a live run follows the skill is the
owner's manual run on his computer, recorded on the PR (plan 036, C2).
"""

import re
from pathlib import Path
from typing import NoReturn

import pytest

from tests.conftest import write_settings
from tests.test_interactive_step import OWNER_ENV, FakeClaude
from tests.test_setup_command import ALL_ANSWERS, Script, _git
from tests.test_setup_command import _run as _run_setup
from vidhi.cli import step
from vidhi.core.outcome import Outcome
from vidhi.services.existing_code import has_existing_code
from vidhi.services.interactive_step import InteractiveRun, run_interactive_step

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "onboard" / "SKILL.md"


def _run(
    folder: Path, claude: FakeClaude, *, line: str = "lessons", interactive: bool = True
) -> tuple[int, str, list[str]]:
    """Run the onboard step with a fake Claude; exit code, printed lines and records posted."""
    posted: list[str] = []

    def client(project: object, token: str) -> NoReturn:
        """A client factory that notes it was asked for one."""
        posted.append(token)
        raise AssertionError("onboard must post no run record")

    outcome = run_interactive_step(
        "onboard",
        line,
        short=False,
        run=InteractiveRun(
            claude, interactive=interactive, folder=folder, environ=OWNER_ENV, client=client
        ),
    )
    return outcome.code, "\n".join(item.text for item in outcome.lines), posted


def _folded() -> str:
    """The skill's text with whitespace folded to one space."""
    return re.sub(r"\s+", " ", SKILL.read_text(encoding="utf-8"))


@pytest.mark.spec036_AC1
def test_the_step_opens_claude_code_with_the_area_as_the_product_owner(example_repo: Path) -> None:
    claude = FakeClaude()
    code, _, posted = _run(example_repo, claude, line="the lessons area")
    assert code == 0
    [(command, env)] = claude.runs
    assert command[:2] == ["claude", "/vidhi:onboard the lessons area"]
    assert "-p" not in command
    assert env["HARNESS_ROLE"] == "product-owner"
    assert posted == []


@pytest.mark.spec036_AC1
def test_no_area_still_starts_so_the_engineer_can_propose_areas(example_repo: Path) -> None:
    claude = FakeClaude()
    code, _, _ = _run(example_repo, claude, line="")
    assert code == 0
    assert claude.runs[0][0][1] == "/vidhi:onboard"


@pytest.mark.spec036_AC1
def test_without_a_terminal_it_stops_and_names_the_onboarding_label(example_repo: Path) -> None:
    claude = FakeClaude()
    code, printed, _ = _run(example_repo, claude, interactive=False)
    assert code == 2
    assert claude.runs == []
    assert "`onboarding` label" in printed
    assert "interview" not in printed


@pytest.mark.spec036_AC1
def test_harness_step_onboard_takes_the_words_as_the_area(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, str]] = []

    def fake(name: str, line: str, **_: object) -> object:
        """Remember the step and the line, and end like a clean run."""
        seen.append((name, line))
        return Outcome()

    write_settings(example_repo)
    monkeypatch.chdir(example_repo)
    monkeypatch.setattr(step, "run_interactive_step", fake)
    for argv, expected in (
        (["onboard", "the", "lessons"], "the lessons"),
        (["onboard"], ""),
    ):
        monkeypatch.setattr("sys.argv", ["harness-step", *argv])
        with pytest.raises(SystemExit) as exit_info:
            step.main()
        assert exit_info.value.code == 0
        assert seen[-1] == ("onboard", expected)


# The skill: the rules the step follows.


@pytest.mark.spec036_AC1
def test_the_skill_proposes_areas_when_none_is_named() -> None:
    assert re.search(r"no area.{0,200}propose", _folded(), re.IGNORECASE)


@pytest.mark.spec036_AC2
def test_the_skill_shows_the_commands_and_runs_only_those_the_owner_agrees_to() -> None:
    text = _folded()
    assert re.search(r"before running anything, show .{0,40}commands", text, re.IGNORECASE)
    assert re.search(r"only (the ones|those) the owner agrees to", text, re.IGNORECASE)


@pytest.mark.spec036_AC3
def test_the_skill_marks_each_behaviour_as_seen_by_running_or_only_read() -> None:
    text = _folded()
    assert "seen by running" in text and "only read" in text
    assert re.search(r"reason.{0,80}could not be run", text, re.IGNORECASE)


@pytest.mark.spec036_AC4
def test_the_two_reports_are_made_apart() -> None:
    text = _folded()
    assert "vidhi:engineer" in text and "vidhi:product-owner" in text
    assert re.search(r"never .{0,40}other('s)? report", text, re.IGNORECASE)


@pytest.mark.spec036_AC5
def test_the_gap_report_has_three_kinds_of_gap() -> None:
    text = _folded()
    for kind in ("done by the code but not written", "written but not done", "done differently"):
        assert kind in text


@pytest.mark.spec036_AC6
@pytest.mark.spec036_AC7
def test_the_owner_settles_each_gap_one_at_a_time_with_a_recommendation() -> None:
    text = _folded()
    assert re.search(r"one gap, or one group of like gaps, at a time", text, re.IGNORECASE)
    assert "recommended answer" in text
    assert "the code is right" in text and "bug" in text and "open" in text


@pytest.mark.spec036_AC8
def test_a_bug_gap_is_written_as_not_yet_working_with_a_linked_issue() -> None:
    text = _folded()
    assert "not yet working" in text
    assert re.search(r"bug issue.{0,80}owner's yes", text, re.IGNORECASE)


@pytest.mark.spec036_AC9
def test_an_open_gap_is_listed_in_the_pr_and_written_on_no_page() -> None:
    assert re.search(r"open.{0,200}on no (product )?page", _folded(), re.IGNORECASE)


@pytest.mark.spec036_AC10
def test_only_product_pages_are_written_in_one_pr_with_the_gap_report() -> None:
    text = _folded()
    assert re.search(r"only .{0,20}product pages", text, re.IGNORECASE)
    assert re.search(r"no code", text, re.IGNORECASE)
    assert "one PR" in text


@pytest.mark.spec036_AC11
def test_a_later_run_asks_only_about_new_or_open_gaps() -> None:
    assert re.search(r"later run.{0,200}new or (were )?(left )?open", _folded(), re.IGNORECASE)


# The setup command names the step; it never runs it.


def _setup(root: Path) -> str:
    """Run harness-init in root with every answer given up front; return what it printed."""
    answers = [a.replace("acme/new", "acme/shop") for a in ALL_ANSWERS]
    code, out = _run_setup(root, Script(), *answers)
    assert code == 0, out
    return out


@pytest.mark.spec036_AC12
def test_setup_on_a_project_with_code_names_the_onboard_step(tmp_path: Path) -> None:
    root = tmp_path / "shop"
    (root / "src").mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    (root / "src" / "app.py").write_text("print('hi')\n", encoding="utf-8")
    _git(root, "add", "-A")
    assert has_existing_code(root)
    assert "harness-step onboard" in _setup(root)


@pytest.mark.spec036_AC12
def test_setup_on_an_empty_project_names_nothing(tmp_path: Path) -> None:
    root = tmp_path / "new"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    assert not has_existing_code(root)
    assert "harness-step onboard" not in _setup(root)
