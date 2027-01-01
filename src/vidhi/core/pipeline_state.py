"""What the pipeline knows about one PR, and the move it chooses from that."""

from collections.abc import Iterable
from dataclasses import dataclass, field, replace

from vidhi.core.ledger import CLOSED, Finding
from vidhi.core.markers import Marker
from vidhi.core.next_step import Stop, for_pipeline, named
from vidhi.core.spec_pr import SPEC_REVIEW, counted_reviews
from vidhi.core.steps import FREEZE_STEPS, MAX_FIX_ROUNDS, PLAN_CHALLENGE


@dataclass(frozen=True)
class PrState:
    """What is known about one PR when choosing the next step."""

    spec_approved: bool
    head: str
    # The criteria that changed after the approval, with their old and new text.
    spec_changes: str = ""
    screens: bool = False
    design_posted: bool = False
    design_approved: bool = False
    bug: bool = False
    records: list[Marker] = field(default_factory=list[Marker])
    findings: tuple[Finding, ...] = ()
    # The steps whose limit the owner's latest /fix has not been used on yet.
    unused_fix: frozenset[str] = frozenset()
    spec_pr: bool = False
    # A dispute about frozen tests: the tests still to be allowed, the step to run again once
    # they are, and the fix rounds given back.
    disputed_tests: tuple[str, ...] = ()
    resume: str = ""
    returned_rounds: int = 0
    # A gap in the plan: still waiting for the owner, and the step to run once the builder may
    # decide it.
    gap_waiting: bool = False
    gap_costly: bool = False
    gap_resume: str = ""
    # Revising the plan after the tests: whether it is under way, how often it was asked, whether
    # tests are written again, and the build runs the revised plan made out of date.
    replanning: bool = False
    revisions: int = 0
    redo_tests: bool = False
    superseded: list[Marker] = field(default_factory=list[Marker])
    plan_posted: bool = False
    plan_approved: bool = False
    # Whether the plan reads differently from the one that was approved.
    plan_changed: bool = False
    # Whether any plan of this PR was ever approved.
    plan_accepted: bool = False
    # False when the spec says the owner need not approve the plan.
    plan_review: bool = True
    revision_waiting: bool = False
    # Whether the lead engineer has read the latest plan, and the plan findings by what they need.
    plan_challenged: bool = False
    plan_to_answer: tuple[str, ...] = ()
    plan_unclosed: tuple[str, ...] = ()
    # The plan findings offered to the owner as risks.
    plan_risks: tuple[str, ...] = ()
    # Whether the latest plan misses parts, so it has to be completed first.
    plan_incomplete: bool = False
    # The plan step's questions with no answer yet.
    plan_questions: tuple[int, ...] = ()
    # The second problems with no answer yet, and the findings left alone until there is one.
    part_asking: tuple[str, ...] = ()
    part_held: tuple[str, ...] = ()
    # The owner's answers: not yet acted on, a drop under way, and how many were given.
    part_due: bool = False
    part_dropping: bool = False
    part_answered: int = 0
    # Choices kept back for their challenge, an answer no plan run has read, and a spec change
    # that no finished plan run has closed.
    choices_waiting: bool = False
    answer_due: bool = False
    plan_work_open: bool = False
    choice_open: bool = False

    def ok_runs(self, step: str) -> list[Marker]:
        """The runs of a step that finished, oldest first; a failed run counts as not done."""
        return [r for r in self.records if r.fields["step"] == step and r.fields["outcome"] == "ok"]

    def ran_here(self, step: str) -> bool:
        """Whether the step finished on the PR's current commit."""
        return any(r.fields.get("head") == self.head for r in self.ok_runs(step))

    def with_status(self, *statuses: str) -> list[str]:
        """The ids of the findings with one of these statuses."""
        return [f.id for f in self.findings if f.status in statuses]

    def build_findings(self, *statuses: str) -> list[str]:
        """The ids of the findings with one of these statuses, without those about the plan."""
        ours = [f.id for f in self.findings if f.step != PLAN_CHALLENGE]
        return [i for i in self.with_status(*statuses) if i in ours]

    def unclosed(self) -> list[Finding]:
        """The findings that are not fixed, dismissed or put off."""
        return [f for f in self.findings if f.status not in CLOSED]

    def named(self, ids: Iterable[str]) -> str:
        """These findings, each on its own line with what is wrong."""
        wanted = set(ids)
        return named(f for f in self.findings if f.id in wanted)

    def picked(self, ids: Iterable[str]) -> tuple[Finding, ...]:
        """These findings, as they are in the list."""
        wanted = set(ids)
        return tuple(f for f in self.findings if f.id in wanted)

    def last_index(self, *steps: str) -> int:
        """Where in the records the latest finished run of any of these steps is, -1 if none."""
        found = [
            i
            for i, r in enumerate(self.records)
            if r.fields["step"] in steps and r.fields["outcome"] == "ok"
        ]
        return found[-1] if found else -1

    def frozen(self) -> bool:
        """Whether the tests were reviewed and may no longer change."""
        return any(
            r.fields["step"] in FREEZE_STEPS and r.fields.get("freeze") for r in self.records
        )

    def rounds_spent(self, step: str, extra: int = 0) -> bool:
        """Whether a step ran as often as the round cap allows and no /fix allows one more."""
        # The first run of each check after a revised plan uses up no round.
        old = [r for r in self.superseded if r.fields["step"] == step]
        runs = len(self.ok_runs(step)) + sum(r.fields["outcome"] == "ok" for r in old)
        runs -= self.revisions if step != "review-tests" or self.redo_tests else 0
        if step == SPEC_REVIEW:
            runs = counted_reviews(self.findings, self.records)
        return runs >= MAX_FIX_ROUNDS + extra and step not in self.unused_fix

    def fix_rounds_spent(self) -> bool:
        """Whether the engineer had every fix round, those given back not counted."""
        rounds = [r for r in (*self.records, *self.superseded) if r.fields["step"] == "fix"]
        spent = len(rounds) - self.returned_rounds - self.revisions >= MAX_FIX_ROUNDS
        return spent and "fix" not in self.unused_fix


@dataclass(frozen=True)
class Move:
    """What comes next: a step to run, or a stop that says what the owner needs to do."""

    step: str | None
    stop: Stop | None = None
    ready: bool = False
    # Whether the step before this stop may have left no word for the owner.
    quiet: bool = False

    def __post_init__(self) -> None:
        """Refuse a move that neither runs a step nor tells the owner anything."""
        if (self.step is None) == (self.stop is None):
            raise ValueError("A move is a step or a stop")

    @property
    def message(self) -> str:
        """What the pipeline tells the owner, "" while there is a step to run."""
        return for_pipeline(self.stop) if self.stop else ""

    def with_last(self, last: str, run_url: str = "") -> "Move":
        """The same move. A quiet stop also shows the team's last message in whole sentences, and
        the run it came from when that is known."""
        if not (self.quiet and self.stop):
            return self
        return replace(
            self, stop=replace(self.stop, run_url=run_url or self.stop.run_url).heard(last)
        )
