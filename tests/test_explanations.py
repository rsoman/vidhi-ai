"""The harness names Python code nobody explained before a reviewer sees it (spec 049)."""

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import git
from tests.fakes import BOT, FakeGitHub
from tests.test_pipeline import Hub
from tests.test_review_on_github import _ok
from vidhi.core.context import PrContext
from vidhi.core.explanations import check_explanations
from vidhi.core.project import Project, load_project
from vidhi.services.around_step import pass_gates
from vidhi.services.gates import GateInput
from vidhi.services.pipeline_plan import plan_feature
from vidhi.services.run_step import ClaudeRun, run_step

OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})
GOOD = '"""A module."""\n\n\ndef greet():\n    """Say hello."""\n'
BAD = GOOD + '\n\ndef test_it():\n    """Test."""\n\n    def spoil():\n        return 1\n'
SPOIL = "No explanation: `spoil` in tests/test_x.py, line 11. Add one line that says what it does."
TYPESCRIPT = "Not checked: web/app.ts (only Python is checked)."
CHECK = "## Self-check\n\n### What else uses this\n\nNothing.\n"


@pytest.mark.spec049_AC2
def test_each_place_without_an_explanation_is_named() -> None:
    text = (
        "class Box:\n    size = 1\n\n    def open(self):\n        # Lift the lid.\n        pass\n\n"
        "async def wait():\n    pass\n"
    )
    found = check_explanations([("a.py", text), ("tests/test_x.py", BAD), ("b.py", GOOD)])
    assert found.unread == ()
    assert found.missing[-1] == SPOIL
    assert [line.split(". Add")[0] for line in found.missing[:3]] == [
        "No explanation: `Box` in a.py, line 1",
        "No explanation: `open` in a.py, line 4",
        "No explanation: `wait` in a.py, line 8",
    ]


@pytest.mark.spec049_AC2
def test_the_typed_forms_of_one_function_need_no_explanation() -> None:
    text = (
        "@overload\ndef f(a: int) -> int: ...\n@typing.overload\ndef f(a: str) -> str: ...\n"
        'def f(a):\n    """Return a."""\n    return a\n'
    )
    assert check_explanations([("a.py", text)]).missing == ()


@pytest.mark.spec049_AC3
def test_code_the_check_did_not_read_is_named() -> None:
    files = [
        ("web/app.ts", "function f() {}"),
        ("old.py", "def broken(:\n"),
        ("logo.png", ""),
        ("README.md", "# Hi"),
        ("zero.py", "a = 1\0"),
    ]
    found = check_explanations(files)
    assert found.missing == ()
    assert found.unread == (
        TYPESCRIPT,
        "Not checked: old.py (Python cannot read it).",
        "Not checked: zero.py (Python cannot read it).",
    )


# After the engineer pushed ------------------------------------------------------------------------


@pytest.fixture
def repo(git_repo: Path) -> Path:
    """The example project as a git repository with one commit."""
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-qm", "Start")
    return git_repo


@pytest.fixture
def project(repo: Path) -> Project:
    """The example project."""
    return load_project(repo)


def _github(repo: Path) -> FakeGitHub:
    """A PR that starts at the repository's commit."""
    head = git(repo, "rev-parse", "HEAD")
    return FakeGitHub(head_sha=head, base_sha=head)


def _push(repo: Path, github: FakeGitHub, files: dict[str, str]) -> None:
    """Commit these files and make the commit the PR's current one."""
    for path, text in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text, encoding="utf-8")
        github.contents[path] = text
    github.files = sorted({*github.files, *files})
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Work")
    github.head_sha = git(repo, "rev-parse", "HEAD")


def _implement(project: Project, github: FakeGitHub, during: Callable[[], object]) -> int:
    """Run the build step while this happens."""

    def claude(command: list[str], env: dict[str, str]) -> str:
        during()
        github.create_comment(7, CHECK)
        return _ok().stdout

    context = PrContext(project, github, APPROVERS, TRUSTED)
    return run_step("implement", 7, context, ClaudeRun(claude, repo=project.root)).code


def _reports(github: FakeGitHub) -> list[str]:
    """The comments of the explanation check."""
    return [c.body for c in github.comments(7) if "harness-explanations" in c.body]


@pytest.mark.spec049_AC2
@pytest.mark.spec049_AC3
def test_the_step_finishes_and_says_what_is_not_explained(repo: Path, project: Project) -> None:
    github = _github(repo)
    files = {"tests/test_x.py": BAD, "src/y.py": "def y():\n    pass\n", "web/app.ts": "let a"}
    assert _implement(project, github, lambda: _push(repo, github, files)) == 0
    [report] = _reports(github)
    assert SPOIL in report
    assert "`y` in src/y.py, line 1" in report
    assert TYPESCRIPT in report

    fixed = {"tests/test_x.py": GOOD, "src/y.py": GOOD}
    assert _implement(project, github, lambda: _push(repo, github, fixed)) == 0
    [report] = _reports(github)
    assert "No explanation" not in report
    assert TYPESCRIPT in report


@pytest.mark.spec049_AC2
def test_a_file_the_pr_did_not_change_is_not_read(repo: Path, project: Project) -> None:
    (repo / "old.py").write_text("def old():\n    pass\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Old")
    github = _github(repo)
    assert _implement(project, github, lambda: _push(repo, github, {"new.py": GOOD})) == 0
    assert _reports(github) == []


# Before a review ----------------------------------------------------------------------------------


def _refusal(project: Project, github: FakeGitHub, step: str) -> str:
    """Why the step may not start, "" when it may."""
    context = PrContext(project, github, APPROVERS, TRUSTED)
    return pass_gates(GateInput(step, context, 7, github.comments(7))) or ""


@pytest.mark.spec049_AC2
@pytest.mark.parametrize("step", ["review-tests", "bug-check", "review"])
def test_no_review_starts_while_an_explanation_is_missing(project: Project, step: str) -> None:
    github = FakeGitHub(files=["tests/test_x.py", "gone.py"])
    github.contents["tests/test_x.py"] = BAD
    assert SPOIL in _refusal(project, github, step)
    assert SPOIL in _refusal(project, github, step)
    [report] = _reports(github)
    assert SPOIL in report
    github.contents["tests/test_x.py"] = GOOD
    assert _refusal(project, github, step) == ""


def _records(hub: Hub, *steps: str, head: str = "h0") -> None:
    """Post finished run records, the last on the current commit unless head says otherwise."""
    for step in steps:
        freeze = " freeze=h0" if step == "review-tests" else ""
        fields = f"project=example role=x step={step} round=1 outcome=ok head={head}{freeze}"
        hub.create_comment(2, f"<!-- harness-run v1 {fields} -->")


@pytest.mark.spec049_AC2
@pytest.mark.spec056_AC4
@pytest.mark.parametrize(
    "done",
    [["tests"], ["tests", "review-tests", "implement"]],
)
def test_the_pipeline_sends_the_engineer_first(project: Project, done: list[str]) -> None:
    hub = Hub(files=["tests/test_x.py"], contents={"tests/test_x.py": BAD})
    hub.add_issue(1, "ai:pipeline")
    hub.add_pr(2, 1)
    hub.create_comment(2, "/approve-spec", OWNER)
    _records(hub, "plan", *done)
    context = PrContext(project, hub, APPROVERS, TRUSTED)
    assert plan_feature(context, hub.issue(1), fresh=False).move.step == "triage"
    _records(hub, "triage")
    stopped = plan_feature(context, hub.issue(1), fresh=False).move
    assert stopped.step is None
    assert "explanation" in stopped.message
    assert "`spoil`" in stopped.message
    hub.contents["tests/test_x.py"] = GOOD
    review = "review" if "implement" in done else "review-tests"
    assert plan_feature(context, hub.issue(1), fresh=False).move.step == review


@pytest.mark.spec056_AC4
def test_an_engineer_step_that_leaves_one_out_is_sent_back_once_more(project: Project) -> None:
    hub = Hub(
        files=["tests/test_x.py"], contents={"tests/test_x.py": BAD, "h0:tests/test_x.py": GOOD}
    )
    hub.add_issue(1, "ai:pipeline")
    hub.add_pr(2, 1)
    hub.create_comment(2, "/approve-spec", OWNER)
    # This triage started with everything explained and left one out, so nobody was sent back yet.
    _records(hub, "plan", "tests", "review-tests", "implement", "fix", "fix", "triage")
    context = PrContext(project, hub, APPROVERS, TRUSTED)
    assert plan_feature(context, hub.issue(1), fresh=False).move.step == "triage"


@pytest.mark.spec056_AC5
def test_only_new_and_changed_code_needs_an_explanation() -> None:
    before = (
        "class Box:\n    size = 1\n\n    def open(self):\n        pass\n\n"
        "def old():\n    return 1\n\n\ndef changed():\n    return 1\n"
    )
    after = (
        "class Box:\n    size = 1\n\n    def open(self):\n        pass\n\n"
        "    def shut(self):\n        pass\n\n"
        "def old():\n    return 1\n\n\ndef changed():\n    return 2\n\n\n"
        "def new():\n    pass\n"
    )
    found = check_explanations([("a.py", after)], before={"a.py": before})
    assert [line.split("`")[1] for line in found.missing] == ["shut", "changed", "new"]


@pytest.mark.spec056_AC5
def test_a_changed_class_line_and_a_removed_explanation_count() -> None:
    before = 'class Box:\n    size = 1\n\n\ndef f():\n    """Say."""\n    return 1\n'
    after = "class Box:\n    size = 2\n\n\ndef f():\n    return 1\n"
    found = check_explanations([("a.py", after)], before={"a.py": before})
    assert [line.split("`")[1] for line in found.missing] == ["Box", "f"]


@pytest.mark.spec056_AC5
def test_an_old_function_in_a_changed_file_is_not_named(repo: Path, project: Project) -> None:
    (repo / "old.py").write_text("def old():\n    pass\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Old")
    github = _github(repo)
    changed = 'def old():\n    pass\n\n\ndef new():\n    """Say."""\n'
    assert _implement(project, github, lambda: _push(repo, github, {"old.py": changed})) == 0
    assert _reports(github) == []


@pytest.mark.spec056_AC5
def test_a_line_moved_out_of_a_block_is_a_change() -> None:
    before = "def f(a):\n    if a:\n        g()\n        h()\n"
    after = "def f(a):\n    if a:\n        g()\n    h()\n"
    assert check_explanations([("a.py", after)], before={"a.py": before}).missing != ()


@pytest.mark.spec056_AC5
def test_what_only_the_default_branch_changed_is_not_named(project: Project) -> None:
    fork = "def old():\n    return 1\n"
    github = FakeGitHub(files=["a.py"], merged_from="fork")
    github.contents["a.py"] = fork + '\n\ndef new():\n    """Say."""\n'
    github.contents["fork:a.py"] = fork
    github.contents["base000:a.py"] = "def old():\n    return 2\n"
    assert _refusal(project, github, "review") == ""


def test_the_command_and_the_comment_shorten_a_long_list_the_same_way() -> None:
    """Both use one function, so a long list reads alike in both places."""
    from vidhi.services.explanations import MOST_LINES, shortened

    lines = tuple(f"line {n}" for n in range(MOST_LINES + 3))
    assert shortened(lines)[-1] == "And 3 more."
    assert len(shortened(lines)) == MOST_LINES + 1
