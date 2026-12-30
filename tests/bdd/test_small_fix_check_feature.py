"""Steps for features/small_fix_check.feature. GitHub is an in-memory stand-in; git is real."""

import importlib
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.conftest import git
from tests.fakes import BOT, FakeGitHub
from tests.test_pipeline_moves import finding
from vidhi.core.box_commands import NEEDS_COMMITS, BoxCall, command_refusal
from vidhi.core.context import PrContext
from vidhi.core.ledger import Finding, Ledger, save_ledger
from vidhi.core.project import load_project
from vidhi.services.explanations import missing_before_review, report_pushed
from vidhi.services.fix_loop import step_prompt

scenarios("small_fix_check.feature")

STEPS = {"the review": "review", "QA": "qa"}
CLEAN = "Every Python function, method and class in the changed files has an explanation."
GOOD = '"""A file."""\n\n\ndef said():\n    """Say it."""\n'


@dataclass
class World:
    """One scenario's PR, findings and what was said."""

    repo: Path
    base: str
    github: FakeGitHub = field(default_factory=lambda: FakeGitHub(head_sha="c1"))
    findings: dict[str, Finding] = field(default_factory=dict[str, Finding])
    prompt: str = ""
    code: object = None
    said: str = ""
    before: tuple[str, str, int] = ("", "", 0)
    gate: list[str] = field(default_factory=list[str])
    comment: str = ""

    def record(self, step: str, outcome: str = "ok", **fields: object) -> None:
        """Post a run record as the agent App, at the PR's commit now."""
        more = "".join(f"{name}={value} " for name, value in fields.items())
        self.github.post_as(
            BOT,
            f"<!-- harness-run v1 project=example role=engineer step={step} round=1 "
            f"outcome={outcome} head={self.github.head_sha} {more}-->",
        )

    def save(self) -> None:
        """Write the findings list on the PR."""
        save_ledger(
            self.github, pr=7, ledger=Ledger(tuple(self.findings.values())), project="example"
        )

    def move_on(self) -> None:
        """The PR gets its next commit: c1 becomes c2, and so on."""
        self.github.head_sha = f"c{int(self.github.head_sha[1:]) + 1}"


@pytest.fixture
def world(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    """An empty repository as the PR's base, and a PR at commit c1."""
    monkeypatch.chdir(git_repo)
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "base")
    made = World(git_repo, git(git_repo, "rev-parse", "HEAD"))
    made.github.base_sha = made.base
    return made


def _context(world: World) -> PrContext[FakeGitHub]:
    """The harness's view of the PR."""
    project = load_project(world.repo)
    return PrContext(project, world.github, frozenset(), frozenset({BOT}))


# The check's size ---------------------------------------------------------------------------


@given("a PR built at c1, reviewed and signed off by QA at c1")
def reviewed_and_signed(world: World) -> None:
    """The build, the review and QA all ended well at c1."""
    for step in ("implement", "review", "qa"):
        world.record(step)


@given("a PR built at c1 and reviewed at c1, with no QA run yet")
def reviewed_only(world: World) -> None:
    """The build and the review ended well at c1."""
    for step in ("implement", "review"):
        world.record(step)


@given("a PR built at c1 with no review yet")
def built_only(world: World) -> None:
    """Only the build ended well."""
    world.record("implement")


@given(parsers.parse('finding "{finding_id}" is not blocking'))
def small_finding(world: World, finding_id: str) -> None:
    """A finding that waits for the engineer and does not block."""
    world.findings[finding_id] = finding(finding_id, "accepted", blocking=False)
    world.save()


@given(parsers.parse('finding "{finding_id}" is blocking'))
def big_finding(world: World, finding_id: str) -> None:
    """A finding that waits for the engineer and blocks."""
    world.findings[finding_id] = finding(finding_id, "accepted", blocking=True)
    world.save()


@given(parsers.parse('a fix answered "{ids}"'))
def fix_answered(world: World, ids: str) -> None:
    """A fix run ended well, and the PR has a new commit."""
    world.record("fix", answered=ids)
    world.move_on()


@given(parsers.parse('a fix that did not finish answered "{ids}"'))
def fix_failed(world: World, ids: str) -> None:
    """A fix run ended in an error, and the PR has a new commit."""
    world.record("fix", outcome="error", answered=ids)
    world.move_on()


@given("a fix that names no finding")
def fix_names_none(world: World) -> None:
    """A fix run from before records named the findings."""
    world.record("fix")
    world.move_on()


@given(parsers.parse('the owner blocks "{finding_id}"'))
def owner_blocks(world: World, finding_id: str) -> None:
    """The owner's block comment has made the finding blocking."""
    world.findings[finding_id] = replace(world.findings[finding_id], blocking=True)
    world.save()


@given(parsers.parse("the review and QA ended well at {commit}"))
def both_ended(world: World, commit: str) -> None:
    """Both steps ended well at the PR's commit now."""
    assert world.github.head_sha == commit
    world.record("review")
    world.record("qa")


@given(parsers.parse("the review ended in an error at {commit}"))
def review_failed(world: World, commit: str) -> None:
    """The review ended in an error at the PR's commit now."""
    assert world.github.head_sha == commit
    world.record("review", outcome="error")


@when(parsers.re("(?P<step>the review|QA) is about to start"))
def about_to_start(world: World, step: str) -> None:
    """Build the prompt the step would get."""
    context = _context(world)
    world.prompt = step_prompt(
        STEPS[step], 7, context, (), world.github.comments(7), head=world.github.head_sha
    )


@then(parsers.parse('its prompt says "{words}"'))
def prompt_says(world: World, words: str) -> None:
    """The prompt holds these words."""
    assert words in world.prompt, world.prompt


@then(parsers.parse('its prompt does not say "{words}"'))
def prompt_does_not_say(world: World, words: str) -> None:
    """The prompt lacks these words."""
    assert words not in world.prompt, world.prompt


@then(parsers.parse('its prompt is only "{words}"'))
def prompt_only(world: World, words: str) -> None:
    """Nothing was added to the skill's name and the PR."""
    assert world.prompt == words, world.prompt


@then("its prompt has no check scope")
def no_scope(world: World) -> None:
    """Nothing about the size of the check is added."""
    assert "Check scope" not in world.prompt, world.prompt


# The early explanation check ----------------------------------------------------------------


def _commit(world: World, path: str, body: str) -> None:
    """Write one file, commit it, and tell the fake PR that it changes it."""
    target = world.repo / path
    target.write_text(body, encoding="utf-8")
    git(world.repo, "add", "-A")
    git(world.repo, "commit", "-q", "-m", f"add {path}")
    world.github.files.append(path)
    world.github.contents[path] = body


@given("a committed Python file with a function that has no explanation")
def bare_function(world: World) -> None:
    """One function with no docstring."""
    _commit(world, "app.py", "def bare():\n    return 1\n")


@given("a committed Python file whose functions all have an explanation")
def explained(world: World) -> None:
    """Nothing to name."""
    _commit(world, "app.py", GOOD)


@given("a committed Python file that Python cannot read")
def unreadable(world: World) -> None:
    """A file with a syntax error."""
    _commit(world, "broken.py", "def broken(:\n")


@given("a committed TypeScript file")
def typescript(world: World) -> None:
    """A file in a language the check does not read."""
    _commit(world, "web.ts", "function f() {}\n")


@given("one file is changed and another added without committing them")
def uncommitted(world: World) -> None:
    """One tracked file differs and one new file exists."""
    (world.repo / "app.py").write_text("def bare():\n    return 2\n", encoding="utf-8")
    (world.repo / "extra.py").write_text("x = 1\n", encoding="utf-8")


@given("the PR's base commit is not in the clone")
def missing_base(world: World) -> None:
    """GitHub names a commit this clone lacks."""
    world.github.base_sha = "0" * 40


def _state(world: World) -> tuple[str, str, int]:
    """The commit, the changed files and the number of comments."""
    head = git(world.repo, "rev-parse", "HEAD")
    return head, git(world.repo, "status", "--porcelain"), len(world.github.stored)


@when("the engineer runs the early explanation check")
def early_check(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Run the command as the engineer does, and keep what it said."""
    command = importlib.import_module("vidhi.cli.explanations")
    monkeypatch.setattr(command, "client_for", lambda _: world.github)
    monkeypatch.setattr(sys, "argv", ["harness-explanations", "check", "7"])
    world.before = _state(world)
    with pytest.raises(SystemExit) as ended:
        command.main()
    out = capsys.readouterr()
    world.code, world.said = ended.value.code, out.out + out.err


@when("the harness checks the same commit after the push")
def after_push(world: World) -> None:
    """The comment the harness posts after the push, and the gate before the review."""
    context = _context(world)
    report_pushed(context, 7, world.repo)
    world.comment = "\n".join(c.body for c in world.github.stored)
    world.gate = missing_before_review(context, 7)


@when("the container asks for the early explanation check")
def container_asks(world: World) -> None:
    """The request the stand-in sends."""
    world.said = ""
    world.code = command_refusal(BoxCall("harness-explanations", ("check", "7"), "", "", "", b""))


@then(parsers.parse('it ends with {code:d} and says "{words}"'))
def ends_and_says(world: World, code: int, words: str) -> None:
    """The exit code and some of the words."""
    assert (world.code, words in world.said) == (code, True), world.said


@then(parsers.parse('it says "{words}"'))
def says(world: World, words: str) -> None:
    """Some of the words."""
    assert words in world.said, world.said


@then(parsers.parse('it does not say "{words}"'))
def does_not_say(world: World, words: str) -> None:
    """Not these words."""
    assert words not in world.said, world.said


@then("the comment says what the command said, and the gate names the same places")
def same_lines(world: World) -> None:
    """The three say the same, and none says more."""
    said = {
        line
        for line in world.said.splitlines()
        if line.startswith(("No explanation", "Not checked"))
    }
    posted = {
        line.removeprefix("- ") for line in world.comment.splitlines() if line.startswith("- ")
    }
    assert said, world.said
    assert posted == said, (posted, said)
    assert world.gate and set(world.gate) <= said, world.gate


@then("the PR has no new comment and no file differs from before")
def untouched(world: World) -> None:
    """Nothing was posted or changed."""
    assert _state(world) == world.before, world.said


@then(parsers.parse("the gate names `{name}` in {path}"))
def gate_names(world: World, name: str, path: str) -> None:
    """The gate's answer holds the place."""
    assert any(f"`{name}` in {path}" in line for line in world.gate), world.gate


@then(parsers.parse('it ends with 1, says "{words}" and names both'))
def names_both(world: World, words: str) -> None:
    """Both uncommitted files are listed."""
    assert world.code == 1, world.said
    assert words in world.said, world.said
    assert "app.py" in world.said and "extra.py" in world.said, world.said


@then("the harness accepts it and takes the container's commits")
def accepted(world: World) -> None:
    """The command is on the lists the harness reads."""
    assert world.code == "", world.code
    assert ("harness-explanations", "check") in NEEDS_COMMITS
