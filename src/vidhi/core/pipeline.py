"""What the pipeline does next, and which GitHub events start it.

Why pure functions: the rules about what runs and where it stops decide how much of the owner's
subscription is spent, so they are kept free of GitHub and tested on plain data.

The next step is never stored. It is worked out each time from what is already on the PR (run
records, the findings ledger, gate comments, walkthrough markers), so a step run by hand counts
the same as one the pipeline ran.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, cast

from vidhi.core.commands import APPROVE_DESIGN, APPROVE_SPEC, FIX, is_command
from vidhi.core.github import Comment
from vidhi.core.ledger import Finding, parse_ruling
from vidhi.core.markers import Marker
from vidhi.core.spec_pr import SPEC_REVIEW, open_blocking_findings
from vidhi.core.steps import FINDING_STEPS, FREEZE_STEPS, MAX_FIX_ROUNDS

# The label an approver puts on an issue to start the pipeline.
READY = "ready"
# The statuses of a spec finding the product owner still has to answer.
ANSWERABLE = ("open", "accepted", "upheld")


@dataclass(frozen=True)
class PrState:
    """Where one PR stands, as far as choosing the next step needs to know.

    records are the trusted run records, oldest first. walkthrough_heads are the commits that have
    a walkthrough. fixes is how many times an approver commented /fix, each allowing one more round.
    spec_pr is True while the PR changes nothing but specs and product pages.
    """

    spec_approved: bool
    head: str
    screens: bool = False
    design_posted: bool = False
    design_approved: bool = False
    bug: bool = False
    records: list[Marker] = field(default_factory=list[Marker])
    findings: tuple[Finding, ...] = ()
    walkthrough_heads: frozenset[str] = frozenset()
    fixes: int = 0
    spec_pr: bool = False

    def ok_runs(self, step: str) -> list[Marker]:
        """The runs of a step that finished, oldest first; a failed run counts as not done."""
        return [r for r in self.records if r.fields["step"] == step and r.fields["outcome"] == "ok"]

    def ran_here(self, step: str) -> bool:
        """Whether the step finished on the PR's current commit."""
        return any(r.fields.get("head") == self.head for r in self.ok_runs(step))

    def with_status(self, *statuses: str) -> list[str]:
        """The ids of the findings with one of these statuses."""
        return [f.id for f in self.findings if f.status in statuses]

    def last_index(self, *steps: str) -> int:
        """Where in the records the latest finished run of any of these steps is, -1 if none."""
        found = [
            i
            for i, r in enumerate(self.records)
            if r.fields["step"] in steps and r.fields["outcome"] == "ok"
        ]
        return found[-1] if found else -1

    def rounds_spent(self, step: str, extra: int = 0) -> bool:
        """Whether a step already ran as often as the round cap allows (plus the owner's /fix)."""
        return len(self.ok_runs(step)) >= MAX_FIX_ROUNDS + extra + self.fixes


@dataclass(frozen=True)
class Move:
    """What comes next: a step to run, or a stop with what the owner needs to do.

    ready is True when the PR is finished and only the owner's merge is left.
    """

    step: str | None
    message: str = ""
    ready: bool = False


def _gate(message: str) -> Move:
    """A stop that waits for the owner."""
    return Move(None, message)


def _stuck(what: str) -> Move:
    """A stop at a round cap, naming the command that allows one more round."""
    return _gate(f"{what} Comment `{FIX.word}` for one more round, take the PR over, or close it.")


def _spec_review(state: PrState) -> Move | None:
    """QA reviews a spec PR on each new commit; the product owner answers the open findings."""
    if state.spec_pr and not state.ran_here(SPEC_REVIEW):
        if state.rounds_spent(SPEC_REVIEW, extra=1):
            return _stuck("The spec review round cap was reached.")
        return Move(SPEC_REVIEW)
    waiting = [f.id for f in state.findings if f.step == SPEC_REVIEW and f.status in ANSWERABLE]
    if waiting and state.last_index("spec-answer") < state.last_index(SPEC_REVIEW):
        return Move("spec-answer")
    return None


def _approvals(state: PrState, _fresh: bool) -> Move | None:
    """The owner's gates before anything is built: the criteria, the design, the disputes."""
    review = _spec_review(state)
    if review:
        return review
    blocking = open_blocking_findings(state.findings)
    if blocking:
        ids = ", ".join(blocking)
        disputed = state.with_status("disputed")
        what = "Rule on the disputed ones with `/uphold <id>` or `/dismiss <id>`."
        return _gate(
            f"An approval does not count while blocking spec findings are open ({ids}). "
            + (what if disputed else "The product owner has to answer them first (spec-answer).")
        )
    if not state.bug and not state.spec_approved:
        return _gate(f"Approve the acceptance criteria: comment `{APPROVE_SPEC.word}`.")
    if state.screens and not state.design_approved:
        if not state.design_posted:
            return _gate(
                "This spec changes screens. Run the design step in a claude.ai session, then "
                f"comment `{APPROVE_DESIGN.word}`."
            )
        return _gate(f"Approve the design: comment `{APPROVE_DESIGN.word}`.")
    disputed = state.with_status("disputed")
    if disputed:
        return _gate(
            f"Rule on the disputed findings ({', '.join(disputed)}) with `/uphold <id>` or "
            "`/dismiss <id>`."
        )
    return None


def _answer_findings(state: PrState, fresh: bool) -> Move | None:
    """Test findings are triaged as soon as they appear; accepted and upheld ones are fixed."""
    if any(i.startswith("T") for i in state.with_status("open")):
        return _triage(state, fresh)
    waiting = state.with_status("accepted", "upheld")
    if not waiting:
        return None
    if len([r for r in state.records if r.fields["step"] == "fix"]) >= MAX_FIX_ROUNDS + state.fixes:
        return _stuck(f"Fix round cap reached with {', '.join(waiting)} still to fix.")
    if state.ran_here("fix") and not fresh:
        return _gate(f"The fix step changed nothing; {', '.join(waiting)} still to fix.")
    return Move("fix")


def _triage(state: PrState, fresh: bool) -> Move:
    """Triage, unless the latest findings were already triaged and are still open.

    The findings count as answered when triage ran after the latest run of any step that reports
    findings (test review, bug check, review or QA).
    """
    answered = state.last_index("triage") > state.last_index(*FINDING_STEPS)
    if answered and not fresh:
        return _gate("Findings are still open after triage. See the findings on the PR.")
    return Move("triage")


def _producing(state: PrState, step: str, fresh: bool) -> Move | None:
    """Run a step that pushes commits (tests, implement) once.

    A finished run on the current commit pushed nothing (a test dispute, or nothing to do), so it
    is not repeated on its own; a restart by the owner (fresh) tries it once more.
    """
    if not state.ok_runs(step):
        return Move(step)
    if state.ran_here(step):
        if fresh:
            return Move(step)
        return _gate(f"The {step} step pushed nothing. Read its comment on the PR.")
    return None


def _freeze_tests(state: PrState, fresh: bool) -> Move | None:
    """Before any code, the tests are written, then reviewed until they are frozen."""
    frozen = any(r.fields["step"] in FREEZE_STEPS and r.fields.get("freeze") for r in state.records)
    if frozen:
        return None
    check = "bug-check" if state.bug else "review-tests"
    if not state.bug:
        tests = _producing(state, "tests", fresh)
        if tests:
            return tests
    if state.rounds_spent(check, extra=1):
        return _stuck("The tests were not frozen within the round cap.")
    changed_since = state.last_index("triage", "fix") > state.last_index(check)
    if state.ran_here(check) and not changed_since and not fresh:
        return _gate(f"The {check} step did not freeze the tests. Read its findings on the PR.")
    return Move(check)


def _build(state: PrState, fresh: bool) -> Move | None:
    """Write the code, then have it reviewed and accepted on the commit as it is now."""
    code = _producing(state, "implement", fresh)
    if code:
        return code
    for step in ("review", "qa"):
        if not _checked(state, step):
            if step == "review" and state.rounds_spent(step, extra=1):
                return _stuck("Review round cap reached.")
            return Move(step)
    if state.with_status("open"):
        return _triage(state, fresh)
    if state.bug and not state.ok_runs("page-status"):
        return Move("page-status")
    return None


def _checked(state: PrState, step: str) -> bool:
    """Whether review or QA has looked at the PR as it is now.

    That is a run on the current commit. A bug PR also counts a run on the commit the page-status
    step started from, while no code step ran since: that step changes only a product page, so
    its commit needs no second review.
    """
    if state.ran_here(step):
        return True
    pages = state.last_index("page-status")
    if pages < 0 or state.last_index("fix", "implement") > pages:
        return False
    started_from = state.records[pages].fields.get("head")
    return any(r.fields.get("head") == started_from for r in state.ok_runs(step))


def _finish(state: PrState, fresh: bool) -> Move:
    """Explain the finished PR, then wait for the owner's merge."""
    if state.head in state.walkthrough_heads:
        return Move(None, "The PR is ready: read the walkthrough and merge it.", ready=True)
    if state.ran_here("walkthrough") and not fresh:
        return _gate("The walkthrough step posted no walkthrough for this commit.")
    return Move("walkthrough")


# The stages in order; the first one with something to say decides.
STAGES = (_approvals, _answer_findings, _freeze_tests, _build)


def next_move(state: PrState, fresh: bool = False) -> Move:
    """The next step for a PR, or the stop it is waiting at.

    fresh is True for the first step after the owner started or restarted the feature, which may
    repeat a step that achieved nothing last time.
    """
    for stage in STAGES:
        move = stage(state, fresh)
        if move:
            return move
    return _finish(state, fresh)


@dataclass(frozen=True)
class Trigger:
    """An event that may start work: "ready" (an issue was labelled) or "gate" (a gate comment on
    a PR), the issue or PR number, and the comment. For a label, comment holds only who did it."""

    kind: str
    number: int
    comment: Comment


def is_gate_comment(body: str) -> bool:
    """Whether a comment is one of the commands the pipeline continues on, written the way the
    gates and the ledger read it."""
    if is_command(body, APPROVE_SPEC.word) or is_command(body, APPROVE_DESIGN.word):
        return True
    return body.strip() == FIX.word or parse_ruling(body) is not None


def read_trigger(event_name: str, event: Mapping[str, Any]) -> Trigger | None:
    """The trigger in a GitHub event, or None when the event starts nothing.

    Who sent it is not judged here; the caller checks the approvers, so it can answer others.
    """
    issue = cast(dict[str, Any], event.get("issue") or {})
    action = str(event.get("action", ""))
    if event_name == "issues" and action == "labeled":
        label = cast(dict[str, Any], event.get("label") or {})
        if label.get("name") != READY:
            return None
        sender = cast(dict[str, Any], event.get("sender") or {})
        who = Comment(0, "", str(sender.get("login", "")))
        return Trigger("ready", int(issue["number"]), who)
    if event_name == "issue_comment" and action == "created" and "pull_request" in issue:
        data = cast(dict[str, Any], event.get("comment") or {})
        body = str(data.get("body") or "")
        if not is_gate_comment(body):
            return None
        user = cast(dict[str, Any], data.get("user") or {})
        comment = Comment(int(data["id"]), body, str(user.get("login", "")))
        return Trigger("gate", int(issue["number"]), comment)
    return None
