"""The engineer brings a PR that conflicts with the default branch up to date (step update)."""

import io
import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import ClassVar

import pytest

from tests.conftest import git, write_settings
from tests.fakes import BOT, FakeGitHub
from tests.test_pipeline import Hub
from tests.test_review_on_github import _ok
from vidhi.cli.hook import run_hook
from vidhi.core.context import PrContext
from vidhi.core.guard import also_writes, decide
from vidhi.core.project import Project, load_project
from vidhi.core.test_dispute import DisputedTest, dispute_comment, dispute_standing
from vidhi.services import update_branch
from vidhi.services.pipeline_plan import plan_feature
from vidhi.services.run_step import ClaudeRun, run_step

OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})
PAGE = "docs/product/greeting.md"


@pytest.fixture
def work(tmp_path: Path) -> Path:
    """A clone on a branch that changes a product page, with its origin next to it."""
    origin, clone = tmp_path / "origin.git", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True)
    git(clone, "config", "user.email", "test@example.invalid")
    git(clone, "config", "user.name", "Test")
    write_settings(clone)
    _write(clone, PAGE, "Hello.\n")
    _write(clone, ".github/x.yml", "a: 1\n")
    _commit(clone, "Start")
    git(clone, "push", "-q", "origin", "main")
    git(clone, "checkout", "-qb", "feature")
    return clone


@pytest.fixture
def project(work: Path) -> Project:
    """The example project."""
    return load_project(work)


def _write(repo: Path, path: str, text: str) -> None:
    """Write one file, with its folders."""
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text, encoding="utf-8")


def _commit(repo: Path, message: str) -> None:
    """Commit everything."""
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)


def _conflict(work: Path, path: str = PAGE) -> FakeGitHub:
    """Change the same file on main and on the branch, both pushed."""
    git(work, "checkout", "-q", "main")
    _write(work, path, "Hello from main.\n")
    _commit(work, "Main moves on")
    git(work, "push", "-q", "origin", "main")
    git(work, "checkout", "-q", "feature")
    _write(work, path, "Hello from the branch.\n")
    _commit(work, "Branch change")
    git(work, "push", "-q", "origin", "feature")
    return FakeGitHub(
        head_sha=git(work, "rev-parse", "HEAD"),
        base_sha=git(work, "rev-parse", "origin/main"),
        base_ref="main",
    )


def _update(
    project: Project, github: FakeGitHub, during: Callable[[dict[str, str]], object]
) -> tuple[int, str]:
    """Run the update step while Claude does this."""

    def claude(command: list[str], env: dict[str, str]) -> str:
        during(env)
        return _ok().stdout

    context = PrContext(project, github, APPROVERS, TRUSTED)
    outcome = run_step("update", 7, context, ClaudeRun(claude, repo=project.root))
    return outcome.code, "\n".join(line.text for line in outcome.lines)


def _resolve(work: Path, github: FakeGitHub, text: str) -> Callable[[dict[str, str]], None]:
    """Claude writes the page, commits the merge and pushes."""

    def act(env: dict[str, str]) -> None:
        _write(work, PAGE, text)
        git(work, "add", "-A")
        git(work, "commit", "-qm", "Merge main")
        git(work, "push", "-q", "origin", "feature")
        github.head_sha = git(work, "rev-parse", "HEAD")

    return act


def _clean(work: Path, head: str) -> bool:
    """Whether the checkout is back at this commit with nothing half done."""
    half = (work / ".git" / "MERGE_HEAD").exists()
    return not half and git(work, "rev-parse", "HEAD") == head and not git(work, "status", "-s")


@pytest.mark.spec056_AC6
def test_a_conflict_in_a_product_page_is_merged_with_both_sides(
    work: Path, project: Project
) -> None:
    github = _conflict(work)
    seen: dict[str, str] = {}
    resolve = _resolve(work, github, "Hello from main.\nHello from the branch.\n")

    def claude(env: dict[str, str]) -> None:
        seen.update(env)
        resolve(env)

    code, said = _update(project, github, claude)
    assert code == 0, said
    assert seen["VIDHI_CONFLICTS"] == PAGE
    assert git(work, "merge-base", "--is-ancestor", "origin/main", "HEAD") == ""


@pytest.mark.spec056_AC6
@pytest.mark.parametrize("left", ["<<<<<<< ours\nHello.\n", "Hello.\n>>>>>>> theirs\n"])
def test_a_conflict_mark_left_in_fails_the_step(work: Path, project: Project, left: str) -> None:
    github = _conflict(work)
    code, said = _update(project, github, _resolve(work, github, left))
    assert code == 1
    assert "conflict mark" in said


@pytest.mark.spec056_AC6
def test_a_run_that_stops_half_way_is_undone(work: Path, project: Project) -> None:
    github = _conflict(work)
    head = github.head_sha
    code, said = _update(project, github, lambda env: None)
    assert code == 1
    assert "not merged" in said
    assert _clean(work, head)


@pytest.mark.spec056_AC6
def test_a_commit_that_was_not_pushed_is_undone(work: Path, project: Project) -> None:
    github = _conflict(work)
    head = github.head_sha

    def commit_only(env: dict[str, str]) -> None:
        _write(work, PAGE, "Both.\n")
        git(work, "add", "-A")
        git(work, "commit", "-qm", "Merge main")

    assert _update(project, github, commit_only)[0] == 1
    assert _clean(work, head)


@pytest.mark.spec056_AC6
def test_a_conflict_in_a_protected_path_is_left_to_the_owner(work: Path, project: Project) -> None:
    github = _conflict(work, ".github/x.yml")
    head = github.head_sha
    ran: list[int] = []
    code, said = _update(project, github, lambda env: ran.append(1))
    assert code == 1
    assert ran == []
    assert ".github/x.yml" in said
    assert _clean(work, head)


@pytest.mark.spec056_AC6
def test_the_step_does_not_start_on_uncommitted_work(work: Path, project: Project) -> None:
    github = _conflict(work)
    _write(work, PAGE, "Half done.\n")
    code, said = _update(project, github, lambda env: None)
    assert code == 1
    assert "uncommitted" in said
    assert (work / PAGE).read_text("utf-8") == "Half done.\n"


@pytest.mark.spec056_AC6
def test_only_the_conflicting_files_may_be_written_outside_the_engineers_area(
    project: Project,
) -> None:
    def write(path: str, conflicts: str) -> bool:
        call = {"file_path": str(project.root / path)}
        widened = also_writes(project, "engineer", frozenset(conflicts.split()))
        return decide("engineer", "Write", call, widened).allowed

    assert write(PAGE, PAGE)
    assert not write("docs/product/other.md", PAGE)
    assert not write(".github/x.yml", ".github/x.yml")


def _pipeline(project: Project, *answers: bool | None) -> str | None:
    """The step the pipeline picks when the review is next and GitHub answers these in turn."""

    class Answering(Hub):
        """GitHub that works out whether a PR can merge over a few reads."""

        left: ClassVar[list[bool | None]] = list(answers)

        def pull_request(self, pr: int):
            """The PR, with the next answer about merging."""
            found = super().pull_request(pr)
            now = self.left.pop(0) if len(self.left) > 1 else self.left[0]
            return found.__class__(**{**vars(found), "mergeable": now})

    hub = Answering()
    hub.add_issue(1, "ai:pipeline")
    hub.add_pr(2, 1)
    hub.create_comment(2, "/approve-spec", OWNER)
    for step in ("plan", "tests", "review-tests", "implement"):
        freeze = " freeze=h0" if step == "review-tests" else ""
        fields = f"project=example role=x step={step} round=1 outcome=ok head=h0{freeze}"
        hub.create_comment(2, f"<!-- harness-run v1 {fields} -->")
    context = PrContext(project, hub, APPROVERS, TRUSTED)
    return plan_feature(context, hub.issue(1), fresh=False).move.step


@pytest.mark.spec056_AC6
@pytest.mark.parametrize(
    ("answers", "step"),
    [((False,), "update"), ((None, False), "update"), ((True,), "review"), ((None,), "review")],
)
def test_a_conflicting_pr_is_updated_before_the_review(
    project: Project,
    monkeypatch: pytest.MonkeyPatch,
    answers: tuple[bool | None, ...],
    step: str,
) -> None:
    monkeypatch.setattr(update_branch, "WAIT_SECONDS", 0)
    assert _pipeline(project, *answers) == step


@pytest.mark.spec056_AC6
def test_the_guard_reads_the_conflicting_files_from_the_run(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    def blocked() -> int:
        """Ask the hook about a write to the product page."""
        call = {"tool_name": "Write", "tool_input": {"file_path": str(project.root / PAGE)}}
        said = io.StringIO()
        return run_hook(
            io.StringIO(json.dumps(call)), said, role="engineer", project_dir=project.root
        )

    monkeypatch.delenv("VIDHI_CONFLICTS", raising=False)
    assert blocked() == 2
    monkeypatch.setenv("VIDHI_CONFLICTS", PAGE)
    assert blocked() == 0


def _half_merged(work: Path) -> bool:
    """Whether a merge is still waiting in the checkout."""
    return (work / ".git" / "MERGE_HEAD").exists()


@pytest.mark.spec056_AC6
def test_the_step_does_not_start_beside_untracked_files(work: Path, project: Project) -> None:
    github = _conflict(work)
    _write(work, "owner-notes.txt", "Mine.\n")
    code, said = _update(project, github, lambda env: git(work, "add", "-A"))
    assert code == 1
    assert "uncommitted" in said
    assert (work / "owner-notes.txt").read_text("utf-8") == "Mine.\n"


@pytest.mark.spec056_AC6
def test_an_edit_outside_the_conflict_is_undone_too(work: Path, project: Project) -> None:
    git(work, "checkout", "-q", "main")
    _write(work, "backend/app.py", "a = 1\n")
    _commit(work, "Code")
    git(work, "push", "-q", "origin", "main")
    git(work, "checkout", "-q", "feature")
    git(work, "merge", "-q", "main")
    github = _conflict(work)
    head = github.head_sha

    def half(env: dict[str, str]) -> None:
        _write(work, PAGE, "Both.\n")
        git(work, "add", PAGE)
        _write(work, "backend/app.py", "a = 2\n")

    code, said = _update(project, github, half)
    assert code == 1
    assert "not merged" in said
    assert _clean(work, head)


@pytest.mark.spec056_AC6
def test_another_branch_is_never_moved(work: Path, project: Project) -> None:
    github = _conflict(work)
    main = git(work, "rev-parse", "main")

    def wander(env: dict[str, str]) -> None:
        git(work, "merge", "--abort")
        git(work, "checkout", "-q", "main")

    code, said = _update(project, github, wander)
    assert code == 1
    assert git(work, "rev-parse", "main") == main
    assert "feature" in said


@pytest.mark.spec056_AC6
@pytest.mark.parametrize("error", [KeyboardInterrupt, RuntimeError])
def test_a_run_that_is_cut_off_is_undone(
    work: Path, project: Project, error: type[BaseException]
) -> None:
    github = _conflict(work)
    head = github.head_sha

    def cut(env: dict[str, str]) -> None:
        raise error

    with pytest.raises(error):
        _update(project, github, cut)
    assert not _half_merged(work)
    assert _clean(work, head)


@pytest.mark.spec056_AC6
def test_a_merge_does_not_need_the_owners_git_identity(work: Path, project: Project) -> None:
    github = _conflict(work)
    git(work, "config", "--unset", "user.name")
    git(work, "config", "--unset", "user.email")
    seen: list[bool] = []
    _update(project, github, lambda env: seen.append(_half_merged(work)))
    assert seen == [True]


@pytest.mark.spec056_AC6
def test_a_dispute_raised_while_merging_is_fixed_once_allowed() -> None:
    hub = Hub()
    hub.create_comment(2, "/approve-spec", OWNER)
    project = "example"
    tests = [DisputedTest("test_a", "backend/tests/test_a.py", "Expect 2.")]
    hub.create_comment(2, dispute_comment(tests, project=project))
    fields = f"project={project} role=engineer step=update round=1 outcome=ok head=h1"
    hub.create_comment(2, f"<!-- harness-run v1 {fields} -->")
    hub.create_comment(2, "/allow-test-change", OWNER)
    standing = dispute_standing(hub.comments(2), project=project, trusted=TRUSTED, by=APPROVERS)
    assert standing.resume == "fix"


def test_the_update_skill_keeps_the_merge_when_a_test_is_disputed() -> None:
    skill = Path(__file__).parent.parent / "skills" / "update" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    assert "do not stop" in text
    assert "at the end" in text
