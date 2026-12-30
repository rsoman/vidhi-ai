"""Plans and walkthroughs must have the parts that explain the design."""

from pathlib import Path

import pytest

from vidhi.core.context import PrContext
from vidhi.core.document_parts import (
    PLAN_OPENING,
    SMALL_PLAN_OPENING,
    WALKTHROUGH_PARTS,
    plan_problems,
    walkthrough_problems,
)
from vidhi.core.project import load_project
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.plan import waiting_revisions
from vidhi.services.run_step import ClaudeRun, run_step

from .conftest import git, plan_opening
from .fakes import BOT, FakeGitHub, with_result
from .test_plan_review import (
    APPROVE,
    APPROVERS,
    OWNER,
    PLAN,
    PLAN_TEXT,
    SMALL,
    SPEC,
    SPEC_TEXT,
    TRUSTED,
    _challenge,
    _claude,
    _record,
)

ROOT = Path(__file__).resolve().parents[1]
NOTICE = "The plan does not count:"


def plan_of(names: tuple[str, ...], **texts: str) -> str:
    sections = [f"## {name}\n\n{texts.get(name, 'Some words.')}" for name in names]
    return "# Plan 001\n\n" + "\n\n".join(sections) + "\n"


def walkthrough_of(
    names: tuple[str, ...] = WALKTHROUGH_PARTS, texts: dict[str, str] | None = None
) -> str:
    sections = [f"## {name}\n\n{(texts or {}).get(name, 'Some words.')}" for name in names]
    return "# Walkthrough\n\n" + "\n\n".join(sections) + "\n\n<!-- harness-walkthrough v1 -->\n"


@pytest.mark.parametrize("name", PLAN_OPENING)
def test_each_missing_part_of_a_full_plan_is_named(name: str) -> None:
    text = plan_of(tuple(n for n in PLAN_OPENING if n != name))
    assert plan_problems(text, small=False) == [f'"{name}" is missing']


def test_parts_must_be_in_order_filled_and_before_the_rest() -> None:
    names = (PLAN_OPENING[1], PLAN_OPENING[0], *PLAN_OPENING[2:])
    assert plan_problems(plan_of(names), small=False) == ['"The problem" is out of order']
    empty = plan_of(PLAN_OPENING, **{"The choice": ""})
    assert plan_problems(empty, small=False) == ['"The choice" is empty']
    early = plan_of((PLAN_OPENING[0], "Changes", *PLAN_OPENING[1:]))
    assert plan_problems(early, small=False) == ['"Changes" comes before the opening parts']


def test_a_small_plan_needs_only_three_parts() -> None:
    assert plan_problems(plan_of(SMALL_PLAN_OPENING), small=True) == []
    assert plan_problems(plan_of(PLAN_OPENING), small=True) == []
    assert plan_problems(plan_of(PLAN_OPENING[:2]), small=True) == ['"The choice" is missing']


@pytest.mark.parametrize("name", WALKTHROUGH_PARTS)
def test_each_missing_part_of_a_walkthrough_is_named(name: str) -> None:
    text = walkthrough_of(tuple(n for n in WALKTHROUGH_PARTS if n != name))
    assert walkthrough_problems(text) == [f'"{name}" is missing']


def test_a_hidden_line_does_not_fill_the_last_part() -> None:
    text = walkthrough_of(texts={"Where to look": ""})
    assert walkthrough_problems(text) == ['"Where to look" is empty']


def test_at_most_ten_files_are_named() -> None:
    files = "\n".join(f"- `src/{n}.py`: why." for n in range(10))
    ten = walkthrough_of(texts={"Where to look": "Start here:\n" + files})
    assert walkthrough_problems(ten) == []
    eleven = walkthrough_of(texts={"Where to look": files + "\n- `x.py`: why."})
    assert walkthrough_problems(eleven) == ['"Where to look" names 11 files, at most 10']


def test_the_shipped_templates_pass_their_own_check() -> None:
    plan = (ROOT / "templates" / "plan.md").read_text("utf-8")
    assert plan_problems(plan, small=False) == []
    own = (ROOT / "docs" / "plans" / "_template.md").read_text("utf-8")
    assert plan_problems(own, small=False) == []
    walkthrough = (ROOT / "templates" / "walkthrough.md").read_text("utf-8")
    assert walkthrough_problems(walkthrough) == []


@pytest.mark.parametrize(
    ("file", "words"),
    [
        ("skills/plan/SKILL.md", ("only one sensible way", "one job", "repeated", "extended")),
        ("skills/plan/SKILL.md", ("likely", "known from", "does not exist")),
        ("skills/plan-challenge/SKILL.md", ("cannot be followed", "trade-off", "repeats logic")),
        ("agents/engineer.md", ("one job", "repeated", "extended")),
        ("agents/lead-engineer.md", ("one job", "repeated", "extended")),
    ],
)
def test_the_instructions_ask_about_the_design(file: str, words: tuple[str, ...]) -> None:
    text = " ".join((ROOT / file).read_text("utf-8").split())
    for word in words:
        assert word in text


# The plan step ------------------------------------------------------------------------------------


def _start(repo: Path, spec: str = SPEC_TEXT) -> FakeGitHub:
    """A repository and a PR with this spec, approved."""
    (repo / "specs").mkdir()
    (repo / SPEC).write_text(spec, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Spec")
    github = FakeGitHub(head_sha=git(repo, "rev-parse", "HEAD"), files=[SPEC])
    github.contents[SPEC] = spec
    github.post_as(OWNER, "/approve-spec")
    return github


def _run_plan(repo: Path, github: FakeGitHub, plan: str) -> int:
    """One plan run in which the engineer commits this plan."""

    def write() -> None:
        (repo / PLAN).parent.mkdir(parents=True, exist_ok=True)
        (repo / PLAN).write_text(plan, encoding="utf-8")
        git(repo, "add", "docs")
        git(repo, "commit", "-qm", "Plan", "--allow-empty")
        github.head_sha = git(repo, "rev-parse", "HEAD")

    context = PrContext(load_project(repo), github, APPROVERS, TRUSTED)
    claude = with_result(github, "plan", _claude(write))
    return run_step("plan", 7, context, ClaudeRun(claude, repo=repo)).code


def _tests_refusal(repo: Path, github: FakeGitHub) -> str | None:
    context = PrContext(load_project(repo), github, APPROVERS, TRUSTED)
    return gate_refusal(GateInput("tests", context, 7, github.comments(7)))


def _said(github: FakeGitHub) -> str:
    return "\n".join(c.body for c in github.stored)


def _without(text: str, name: str = "The choice") -> str:
    return text.replace(f"## {name}\n\nSome words.\n\n", "")


def test_a_plan_that_misses_a_part_is_refused_with_every_part_named(git_repo: Path) -> None:
    github = _start(git_repo)
    bad = _without(_without(PLAN_TEXT), "Design")
    assert _run_plan(git_repo, github, bad) == 1
    notice = f'{NOTICE} "The choice" is missing; "Design" is missing.'
    assert notice in _said(github)
    assert "/revise-plan" in _said(github)
    assert "outcome=error" in _said(github)


@pytest.mark.parametrize("spec", [SPEC_TEXT, SMALL], ids=["reviewed", "small"])
def test_after_a_rejected_revision_no_approval_counts(git_repo: Path, spec: str) -> None:
    github = _start(git_repo, spec)
    assert _run_plan(git_repo, github, PLAN_TEXT) == 0
    github.create_comment(7, _challenge())
    assert _run_plan(git_repo, github, _without(PLAN_TEXT)) == 1
    github.post_as(OWNER, APPROVE)
    refusal = _tests_refusal(git_repo, github)
    assert refusal is not None and NOTICE in refusal
    assert _run_plan(git_repo, github, PLAN_TEXT + "\nMore.\n") == 0
    github.create_comment(7, _challenge())
    github.post_as(OWNER, APPROVE)
    assert _tests_refusal(git_repo, github) is None


def test_an_early_approval_of_a_rejected_plan_gets_the_same_reply(git_repo: Path) -> None:
    github = _start(git_repo)
    _run_plan(git_repo, github, _without(PLAN_TEXT))
    github.post_as(OWNER, APPROVE)
    _tests_refusal(git_repo, github)
    context = PrContext(load_project(git_repo), github, APPROVERS, TRUSTED)
    run_step("tests", 7, context, ClaudeRun(_claude(), repo=git_repo))
    replies = [c.body for c in github.stored if "harness-command" in c.body]
    assert len(replies) == 1
    assert f'{NOTICE} "The choice" is missing.' in replies[0]


def test_a_plan_run_that_did_not_finish_leaves_the_same_notice(git_repo: Path) -> None:
    github = _start(git_repo)

    def stop_early(command: list[str], env: dict[str, str]) -> str:
        (git_repo / PLAN).parent.mkdir(parents=True, exist_ok=True)
        (git_repo / PLAN).write_text("# Plan\n\n## The problem\n\nHalf.\n", encoding="utf-8")
        git(git_repo, "add", "-A")
        git(git_repo, "commit", "-qm", "Half a plan")
        return ""

    context = PrContext(load_project(git_repo), github, APPROVERS, TRUSTED)
    assert run_step("plan", 7, context, ClaudeRun(stop_early, repo=git_repo)).code == 1
    assert NOTICE in _said(github)


def test_an_old_approved_plan_stays_approved(git_repo: Path) -> None:
    github = _start(git_repo)
    for body in (_record(), _challenge()):
        github.create_comment(7, body)
    github.post_as(OWNER, APPROVE)
    assert _tests_refusal(git_repo, github) is None


# The walkthrough step -----------------------------------------------------------------------------


def test_a_walkthrough_that_misses_a_part_does_not_count(git_repo: Path) -> None:
    github = _start(git_repo)

    def post() -> None:
        head = github.head_sha
        names = tuple(n for n in WALKTHROUGH_PARTS if n != "Tests")
        text = walkthrough_of(names).replace(
            "harness-walkthrough v1", f"harness-walkthrough v1 project=example head={head}"
        )
        github.post_as(BOT, text)

    context = PrContext(load_project(git_repo), github, APPROVERS, TRUSTED)
    outcome = run_step("walkthrough", 7, context, ClaudeRun(_claude(post), repo=git_repo))
    assert outcome.code == 1
    message = 'The walkthrough does not count: "Tests" is missing.'
    message += " Comment `/walkthrough` to try again."
    told = [c.body for c in github.stored if "The walkthrough does not count" in c.body]
    assert told == [f"Your turn.\n\n{message}"]


def test_revise_plan_works_after_a_first_plan_was_refused(git_repo: Path) -> None:
    github = _start(git_repo)
    _run_plan(git_repo, github, _without(PLAN_TEXT))
    github.post_as(OWNER, "/revise-plan add it")
    context = PrContext(load_project(git_repo), github, APPROVERS, TRUSTED)
    waiting = waiting_revisions(context, github.comments(7))
    assert [c.body for c in waiting.waiting] == ["/revise-plan add it"]


def test_an_incomplete_revision_with_no_comment_still_leaves_the_notice(git_repo: Path) -> None:
    github = _start(git_repo, SMALL)
    assert _run_plan(git_repo, github, PLAN_TEXT) == 0

    def revise_and_say_nothing(command: list[str], env: dict[str, str]) -> str:
        (git_repo / PLAN).write_text("# Plan\n\n## The problem\n\nHalf.\n", encoding="utf-8")
        git(git_repo, "add", "docs")
        git(git_repo, "commit", "-qm", "Revise")
        return _claude()(command, env)

    context = PrContext(load_project(git_repo), github, APPROVERS, TRUSTED)
    run = ClaudeRun(revise_and_say_nothing, repo=git_repo)
    assert run_step("plan", 7, context, run).code == 1
    refusal = _tests_refusal(git_repo, github)
    assert refusal is not None and NOTICE in refusal


def test_a_plan_the_run_did_not_change_is_not_checked(git_repo: Path) -> None:
    github = _start(git_repo)
    (git_repo / "specs" / "000-old.md").write_text("- **AC1** Old.\n", encoding="utf-8")
    (git_repo / "docs" / "plans").mkdir(parents=True)
    (git_repo / "docs" / "plans" / "000-old.md").write_text(
        "## Promises\n\n1. A.\n\n## Tests\n\n- AC1, Promise 1: a.\n", encoding="utf-8"
    )
    git(git_repo, "add", "specs", "docs")
    git(git_repo, "commit", "-qm", "Old work")
    github.files = ["specs/000-old.md", SPEC]
    github.contents["specs/000-old.md"] = "- **AC1** Old.\n"
    assert _run_plan(git_repo, github, PLAN_TEXT) == 0


def test_a_small_spec_keeps_its_three_parts_beside_a_reviewed_one(git_repo: Path) -> None:
    github = _start(git_repo, SMALL)
    (git_repo / "specs" / "000-big.md").write_text("- **AC1** Big.\n", encoding="utf-8")
    git(git_repo, "add", "specs")
    git(git_repo, "commit", "-qm", "Another spec")
    github.files = ["specs/000-big.md", SPEC]
    github.contents["specs/000-big.md"] = "- **AC1** Big.\n"
    big = plan_opening() + "## Promises\n\n1. A.\n\n## Tests\n\n- AC1, Promise 1: a.\n"
    (git_repo / "docs" / "plans").mkdir(parents=True)
    (git_repo / "docs" / "plans" / "000-big.md").write_text(big, encoding="utf-8")
    small = PLAN_TEXT
    for name in ("Approaches", "Design", "What could break it"):
        small = _without(small, name)
    assert _run_plan(git_repo, github, small) == 0, _said(github)
