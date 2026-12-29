"""A PR with an approved spec and a plan, shared by the tests of spec 068."""

from collections.abc import Callable

from tests.fakes import BOT, FakeGitHub
from tests.test_review_on_github import _ok
from vidhi.core.context import PrContext
from vidhi.core.ledger import Finding, Ledger, save_ledger
from vidhi.core.project import Project
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.run_step import ClaudeRun, run_step

OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})
APPROVE = "/approve-plan"
SPEC = "specs/001-greeting.md"
PLAN = "docs/plans/001-greeting.md"
SPEC_TEXT = "# 001\n\n- **Plan review:** needed\n\n- **AC1** The user sees a greeting.\n"
CHANGED_PLAN = (
    "The plan changed since you approved it. The lead engineer reads it again, "
    "then comment `/approve-plan`."
)


def record(step: str, head: str = "c1", outcome: str = "ok", **fields: object) -> str:
    """A run record, cut down to the fields that are read."""
    more = "".join(f"{name}={value} " for name, value in fields.items())
    return (
        f"<!-- harness-run v1 project=example role=engineer step={step} round=1 "
        f"outcome={outcome} head={head} {more}-->"
    )


PLANNED = (BOT, record("plan"))
CHALLENGED = (BOT, record("plan-challenge"))
APPROVED = (OWNER, APPROVE)


def plan_pr(*comments: tuple[str, str], findings: tuple[Finding, ...] = ()) -> FakeGitHub:
    """A PR at commit c1 with an approved spec, a plan, these findings and these comments."""
    github = FakeGitHub(files=[SPEC, PLAN], head_sha="c1")
    github.contents[SPEC] = SPEC_TEXT
    github.contents[PLAN] = "the plan"
    github.post_as(OWNER, "/approve-spec")
    if findings:
        save_ledger(github, pr=7, ledger=Ledger(findings), project="example")
    for author, body in comments:
        github.post_as(author, body)
    return github


def push(github: FakeGitHub, commit: str, plan: str = "the plan") -> None:
    """Move the PR to a new commit whose plan has this text; the old commit keeps its own."""
    github.contents[f"{github.head_sha}:{PLAN}"] = github.contents[PLAN]
    github.head_sha, github.contents[PLAN] = commit, plan


def context(project: Project, github: FakeGitHub) -> PrContext[FakeGitHub]:
    """The harness's view of the PR."""
    return PrContext(project, github, APPROVERS, TRUSTED)


def refusal(step: str, github: FakeGitHub, project: Project) -> str:
    """Why the step may not start on PR 7, or ""."""
    gate = GateInput(step, context(project, github), 7, github.comments(7))
    return gate_refusal(gate) or ""


def bodies(github: FakeGitHub) -> str:
    """Every comment on the PR as one text."""
    return "\n".join(comment.body for comment in github.comments(7))


def claude(
    during: Callable[[], object] | None = None, *, ok: bool = True
) -> Callable[[list[str], dict[str, str]], str]:
    """A stand-in for Claude that does `during`, and finishes well or gets stuck."""

    def run(command: list[str], env: dict[str, str]) -> str:
        if during is not None:
            during()
        said = _ok().stdout
        return said if ok else said.replace('"success"', '"error_max_turns"')

    return run


def step(
    name: str,
    project: Project,
    github: FakeGitHub,
    *,
    ok: bool = True,
    during: Callable[[], object] | None = None,
) -> int:
    """Run one step on PR 7 and give its exit code."""
    run = ClaudeRun(claude(during, ok=ok))
    return run_step(name, 7, context(project, github), run).code
