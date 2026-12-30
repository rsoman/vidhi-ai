"""The list of review findings on a PR, kept in one comment. Every change makes a new list, so a
refused change leaves the old one as it was.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import MISSING, asdict, dataclass, fields, replace
from itertools import pairwise
from typing import Any, Literal, Protocol, cast

from vidhi.core.commands import BLOCK, DEFER, DISMISS, FINDING_ID, UPHOLD
from vidhi.core.markers import read_ledger
from vidhi.core.parts import PartCall, PartError, read_part_call
from vidhi.core.plain_words import PlainWords, read_plain_words
from vidhi.core.root_steps import BY_APPROVER, BY_REVIEWER, ROOT_STEPS, clean_root_step
from vidhi.core.steps import FINDING_LETTERS, PLAN_CHALLENGE

Status = Literal[
    "open", "accepted", "proposed", "deferred", "disputed", "upheld", "dismissed", "resolved"
]

# Allowed status moves. Statuses missing on the left are final.
MOVES: dict[str, frozenset[str]] = {
    "open": frozenset({"accepted", "disputed", "proposed"}),
    "disputed": frozenset({"upheld", "dismissed"}),
    "proposed": frozenset({"open", "upheld", "dismissed", "resolved"}),
    "accepted": frozenset({"resolved", "proposed"}),
    "upheld": frozenset({"resolved"}),
}
# The owner's command that makes a finding blocking, as the first words of a comment: "block R3" .
# Shared by harness-ledger, which acts on it, and the export, which labels it.
BLOCK_COMMAND = re.compile(rf"\A\s*{BLOCK.word}\s+({FINDING_ID})\b")
# The owner's ruling on disputed findings, as the first words of a comment: "/uphold R3" or
# "/dismiss R3 R5: reason". Group 1 is the command, group 2 the rest.
RULING_COMMAND = re.compile(
    rf"\A\s*/({UPHOLD.word[1:]}|{DISMISS.word[1:]})(?![\w-])(.*)\Z", re.DOTALL
)
# One finding id at the start of what is left, after any spaces or commas between ids.
RULING_ID = re.compile(rf"[\s,]*({FINDING_ID})\b")
# What each command does to a disputed finding.
RULING_STATUS = {UPHOLD.word[1:]: "upheld", DISMISS.word[1:]: "dismissed"}
# A finding with one of these is closed: fixed, dismissed by the owner or put off by the owner. It
# cannot be made blocking; the owner raises a new finding instead.
CLOSED = ("resolved", "dismissed", "deferred")
# What a plan finding is about: a numbered promise of the plan or a criterion of the spec.
PLAN_RULE = re.compile(r"\b(?:promise \d+|AC\d+)\b", re.IGNORECASE)
# The JSON block of a ledger comment. \r?\n because a comment saved from the GitHub web editor
# can come back with Windows line endings.
JSON_BLOCK = re.compile(r"```json\r?\n(.*?)\r?\n```", re.DOTALL)
# The most characters GitHub keeps in one comment.
LONGEST_COMMENT = 65536


# The owner's request to put findings off: "/defer R5 after the release".
DEFER_COMMAND = re.compile(rf"\A\s*{DEFER.word}(?![\w-])")


class LedgerError(Exception):
    """A change the ledger refuses."""


@dataclass(frozen=True)
class Ruling:
    """One /uphold or /dismiss comment: the new status, the finding ids and the owner's reason."""

    status: str
    ids: tuple[str, ...]
    reason: str


@dataclass(frozen=True)
class Deferral:
    """One finding the owner puts off ("" when none is named) and the owner's reason."""

    finding_id: str
    reason: str


def parse_defer(body: str) -> list[Deferral]:
    """The findings a comment puts off, in order; empty when it does not start with /defer. One
    line may name several, and each further line that starts with /defer names more."""
    if not DEFER_COMMAND.match(body):
        return []
    groups: list[tuple[list[str], list[str]]] = []
    for line in body.strip().splitlines():
        if DEFER_COMMAND.match(line):
            rest = line.strip().removeprefix(DEFER.word)
            ids, position = _ids_at_start(rest)
            groups.append((ids, [rest[position:].strip().lstrip(":-").strip()]))
        else:
            groups[-1][1].append(line)
    found: dict[str, Deferral] = {}
    for ids, lines in groups:
        reason = "\n".join(lines).strip()
        for finding_id in ids or [""]:
            found[finding_id] = Deferral(finding_id, reason)
    return list(found.values())


def _ids_at_start(rest: str) -> tuple[list[str], int]:
    """The finding ids at the start of the text, and where they end."""
    ids: list[str] = []
    position = 0
    while (found := RULING_ID.match(rest, position)) is not None:
        if found.group(1) not in ids:
            ids.append(found.group(1))
        position = found.end()
    return ids, position


def parse_ruling(body: str) -> Ruling | None:
    """The ruling in a comment, or None. The comment must start with /uphold or /dismiss."""
    match = RULING_COMMAND.match(body)
    if match is None:
        return None
    rest = match.group(2)
    ids, position = _ids_at_start(rest)
    reason = rest[position:].strip().lstrip(":-").strip()
    return Ruling(status=RULING_STATUS[match.group(1)], ids=tuple(ids), reason=reason)


@dataclass(frozen=True)
class Finding:
    """One finding from a review, test review or QA, as the list stores it."""

    id: str
    step: str
    round: int
    blocking: bool
    confidence: Literal["high", "low"]
    rule: str | None
    file: str | None
    line_start: int | None
    line_end: int | None
    evidence: str
    bug: bool = False
    security: bool = False
    repro: str | None = None
    status: Status = "open"
    reply: str = ""
    note: str = ""
    # What goes wrong for whom if a case offered as a risk is not handled.
    harm: str = ""
    # Earlier statuses, oldest first, so the metrics can tell an upheld-then-resolved finding from
    # one resolved without a dispute.
    history: tuple[str, ...] = ()
    # The step where the mistake behind the finding was made, and who named it (reviewer or
    # approver). A finding saved before these existed reads as unknown, named by the reviewer.
    root_step: str = "unknown"
    root_set_by: str = BY_REVIEWER
    # The file and line of the spec or plan that could have prevented it, "" for any other step.
    root_line: str = ""
    # Set by the reviewer when only the owner can say whether the change is right.
    owner_decides: bool = False
    # How many review and QA rounds said whether it is fixed.
    checks: int = 0
    # What anyone can read about it, for the issue made if it is put off.
    plain: PlainWords | None = None
    # What the lead engineer says about the part of the plan it is in.
    part_call: PartCall | None = None

    def __post_init__(self) -> None:
        """Drop the harm line once the finding is no longer a risk, offered or accepted."""
        if self.status not in ("proposed", "dismissed"):
            object.__setattr__(self, "harm", "")

    def as_data(self) -> dict[str, Any]:
        """The finding as JSON data. Empty plain words are left out."""
        data = asdict(self)
        if self.plain is None:
            del data["plain"]
        if self.part_call is None:
            del data["part_call"]
        # Left out when empty, so that an older version can still read a list without risks.
        if not self.harm:
            del data["harm"]
        return data

    @property
    def is_accepted_risk(self) -> bool:
        """Whether an approver accepted it as a risk that is not handled."""
        return self.status == "dismissed" and bool(self.harm) and not self.security

    @property
    def asks_owner(self) -> bool:
        """Whether the reviewer asked the owner to decide, and the owner has not yet."""
        return self.owner_decides and self.status == "open"

    @property
    def waits_for_owner(self) -> bool:
        """Whether the owner has to rule on it before the work goes on."""
        return self.asks_owner or self.status == "disputed"

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "Finding":
        """Build a finding from JSON, refusing missing fields, unknown fields and wrong types."""
        known = {item.name: item for item in fields(Finding)}
        unknown = set(data) - set(known)
        if unknown:
            raise LedgerError(f"Unknown finding fields: {', '.join(sorted(unknown))}")
        required = [
            name
            for name, item in known.items()
            if item.default is MISSING and item.default_factory is MISSING
        ]
        missing = [name for name in required if name not in data]
        if missing:
            raise LedgerError(f"Finding is missing: {', '.join(missing)}")
        # JSON has lists, not tuples: turn a history list into the tuple the field holds.
        if isinstance(data.get("history"), list):
            data = {**data, "history": tuple(cast(list[Any], data["history"]))}
        if "root_step" in data:
            data = {**data, "root_step": clean_root_step(data["root_step"])}
        if "plain" in data:
            words = read_plain_words(data["plain"])
            data = {**data, "plain": None if words == PlainWords() else words}
        if isinstance(data.get("part_call"), dict):
            try:
                data = {**data, "part_call": read_part_call(data["part_call"])}
            except PartError as error:
                raise LedgerError(str(error)) from None
        finding = Finding(**data)
        _check_types(finding)
        return finding


# Expected types per field. bool is checked before int because True is also an int in Python.
FIELD_TYPES: dict[str, tuple[type, ...]] = {
    "id": (str,),
    "step": (str,),
    "round": (int,),
    "blocking": (bool,),
    "confidence": (str,),
    "rule": (str, type(None)),
    "file": (str, type(None)),
    "line_start": (int, type(None)),
    "line_end": (int, type(None)),
    "evidence": (str,),
    "bug": (bool,),
    "security": (bool,),
    "repro": (str, type(None)),
    "status": (str,),
    "reply": (str,),
    "note": (str,),
    "harm": (str,),
    "history": (tuple,),
    "root_step": (str,),
    "root_set_by": (str,),
    "root_line": (str,),
    "owner_decides": (bool,),
    "checks": (int,),
    "plain": (PlainWords, type(None)),
}


def _check_path(finding: Finding) -> None:
    """Refuse a status history that the allowed moves could not have produced."""
    # A finding saved before history was kept is read as it is.
    if not finding.history:
        return
    path = (*finding.history, finding.status)
    # The owner may dismiss a spec finding the team could not close, from any status before.
    given_up = finding.step in ("spec-review", PLAN_CHALLENGE) and finding.status == "dismissed"
    # A question to the owner needs no dispute before the ruling.
    asked = finding.owner_decides and path[:2] in (("open", "upheld"), ("open", "dismissed"))
    if asked:
        path = path[1:]
    # A review may see any finding fixed, and the owner may put any finding off, so the last move
    # can come from any status.
    ended = finding.status in ("resolved", "deferred") and len(path) > 1
    steps = list(pairwise(path[:-1] if given_up or ended else path))
    legal = finding.history[0] == "open" and all(
        after in MOVES.get(before, frozenset()) for before, after in steps
    )
    if not legal:
        raise LedgerError(
            f"{finding.id}: history {' > '.join(path)} is not a path of allowed moves"
        )


def _check_types(finding: Finding) -> None:
    """Refuse a finding with a wrong or impossible value, because anyone with access can edit the
    comment.
    """
    for name, allowed in FIELD_TYPES.items():
        value: object = getattr(finding, name)
        wrong_bool = isinstance(value, bool) and bool not in allowed
        if wrong_bool or not isinstance(value, allowed):
            raise LedgerError(f"Finding field {name} has the wrong type: {value!r}")
    if not re.fullmatch(FINDING_ID, finding.id):
        raise LedgerError(f"Finding id must look like P1, R1, T1, S1 or D1, got {finding.id!r}")
    if finding.confidence not in ("high", "low"):
        raise LedgerError(f"{finding.id}: confidence must be high or low")
    if finding.status not in (*MOVES, "deferred", "dismissed", "resolved"):
        raise LedgerError(f"{finding.id}: unknown status {finding.status!r}")
    history = cast(tuple[object, ...], finding.history)
    if any(not isinstance(item, str) for item in history):
        raise LedgerError(f"{finding.id}: history must list statuses as text")
    _check_path(finding)
    if finding.status == "proposed" and not finding.harm:
        raise LedgerError(f"{finding.id}: a proposed risk needs its harm line")
    if finding.root_step not in ROOT_STEPS or finding.root_set_by not in (BY_REVIEWER, BY_APPROVER):
        raise LedgerError(f"{finding.id}: root step or who set it is not one of the allowed values")
    if finding.round < 1:
        raise LedgerError(f"{finding.id}: round must be a whole number from 1")
    _check_lines(finding)
    _check_plan_finding(finding)


def check_letter(finding: Finding) -> None:
    """Refuse a new finding whose id does not start with its step's letter."""
    letter = FINDING_LETTERS.get(finding.step)
    if letter and not finding.id.startswith(letter):
        raise LedgerError(
            f"{finding.id}: the ids of new {finding.step} findings start with {letter}"
        )


def _check_plan_finding(finding: Finding) -> None:
    """Refuse a plan finding that does not say what in the plan it is about."""
    if finding.id.startswith("P") != (finding.step == PLAN_CHALLENGE):
        raise LedgerError(f"{finding.id}: ids that start with P are for the {PLAN_CHALLENGE} step")
    if finding.step != PLAN_CHALLENGE:
        return
    if not PLAN_RULE.search(finding.rule or ""):
        raise LedgerError(f"{finding.id}: name the promise or criterion, as promise 3 or AC2")
    if finding.bug:
        raise LedgerError(f"{finding.id}: a plan has no code yet, so its finding is not a bug")


def _only_owner_defers(finding: Finding) -> str:
    """Why the team cannot put a finding off, and what it does instead."""
    if finding.step == PLAN_CHALLENGE:
        return (
            f"{finding.id} is a plan finding, so it cannot be deferred: revise the plan or "
            "reject the finding with evidence"
        )
    return (
        f"Only the owner can put a finding off, with `{DEFER.word} {finding.id}`. Fix it or "
        "dispute it."
    )


def _check_lines(finding: Finding) -> None:
    """Refuse a line range that cannot exist."""
    start, end = finding.line_start, finding.line_end
    if start is None:
        if end is not None:
            raise LedgerError(f"{finding.id}: line_end needs a line_start")
        return
    if start < 1:
        raise LedgerError(f"{finding.id}: line_start must be from 1, got {start}")
    if end is not None and end < start:
        raise LedgerError(f"{finding.id}: line_end {end} is before line_start {start}")


@dataclass(frozen=True)
class Ledger:
    """All findings on one PR, in the order they were raised. Immutable: each change returns a new
    Ledger, so a refused change can never leave a half-applied state behind.
    """

    findings: tuple[Finding, ...] = ()

    def get(self, finding_id: str) -> Finding:
        """The finding with this id, or an error that lists the ids still open."""
        for finding in self.findings:
            if finding.id == finding_id:
                return finding
        known = ", ".join(f.id for f in self.findings if f.status in MOVES) or "none"
        raise LedgerError(f"No finding {finding_id}. Open ids: {known}")

    def add(self, finding: Finding) -> "Ledger":
        """A new ledger with the finding appended, once its fields and new id are checked."""
        _check_types(finding)
        if any(existing.id == finding.id for existing in self.findings):
            raise LedgerError(f"Finding {finding.id} already exists")
        return Ledger((*self.findings, finding))

    def add_dict(self, data: dict[str, Any]) -> "Ledger":
        """add() for a finding given as JSON data, as agents hand them over."""
        return self.add(Finding.from_dict(data))

    def move(
        self, finding_id: str, status: str, *, reply: str = "", regression_checked: bool = False
    ) -> "Ledger":
        """A new list with one finding moved to a new status. A bug is resolved only when its test
        fails before the fix and passes after.
        """
        finding = self.get(finding_id)
        if finding.asks_owner:
            raise LedgerError(
                f"Only the owner decides {finding_id}, with {DISMISS.word} {finding_id} or "
                f"{UPHOLD.word} {finding_id}. Leave it as it is"
            )
        if status == "deferred":
            raise LedgerError(_only_owner_defers(finding))
        # A second problem may be seen as fixed while the owner still has its question.
        second = finding.part_call is not None and bool(finding.part_call.second_of)
        gone = second and finding.status == "open" and status == "resolved"
        if status not in MOVES.get(finding.status, frozenset()) and not gone:
            raise LedgerError(f"{finding_id} cannot move from {finding.status} to {status}")
        if status == "resolved" and finding.bug and not regression_checked:
            raise LedgerError(
                f"{finding_id} is a bug: it is resolved only when a regression test failed "
                "before the fix and passes after it"
            )
        # The status it leaves joins its history, so the path it took is never lost.
        moved = replace(
            finding,
            status=cast(Status, status),
            reply=reply or finding.reply,
            history=(*finding.history, finding.status),
        )
        return Ledger(tuple(moved if item.id == finding_id else item for item in self.findings))

    def defer(self, finding_id: str, *, by: str, issue: int) -> "Ledger":
        """A new list in which the owner put the finding off, with the issue that keeps it."""
        finding = self.get(finding_id)
        remark = f"Put off by the owner ({by}): issue #{issue}."
        return self._with(
            replace(
                finding,
                status="deferred",
                history=(*finding.history, finding.status),
                note=f"{finding.note} {remark}".strip(),
            )
        )

    def check(self, finding_id: str, *, fixed: bool, regression_checked: bool = False) -> "Ledger":
        """A new list in which a review or QA round said whether the finding is fixed now. A fixed
        one is closed, whoever fixed it."""
        finding = self.get(finding_id)
        if finding.status in CLOSED:
            raise LedgerError(f"{finding_id} is {finding.status} already")
        if finding.asks_owner or finding.status == "proposed":
            raise LedgerError(f"Only the owner decides {finding_id}. Leave it as it is")
        checked = replace(finding, checks=finding.checks + 1)
        if not fixed:
            return self._with(checked)
        if finding.bug and not regression_checked:
            raise LedgerError(
                f"{finding_id} is a bug: it is resolved only when a regression test failed "
                "before the fix and passes after it"
            )
        history = (*finding.history, finding.status)
        return self._with(replace(checked, status="resolved", history=history))

    def unclosed(self) -> list[Finding]:
        """The findings that are not fixed, dismissed or put off."""
        return [finding for finding in self.findings if finding.status not in CLOSED]

    def _with(self, changed: Finding) -> "Ledger":
        """A new list with this finding in place of the one with its id."""
        return Ledger(tuple(changed if item.id == changed.id else item for item in self.findings))

    def make_blocking(self, finding_id: str, *, by: str) -> "Ledger":
        """A new list in which the finding blocks, because an approver said so."""
        finding = self.get(finding_id)
        if finding.status in CLOSED:
            raise LedgerError(
                f"{finding_id} is {finding.status}, so it cannot be made blocking; "
                "raise a new finding instead."
            )
        if finding.blocking:
            return self
        remark = f"Made blocking by the owner ({by})."
        # The note keeps the harness's earlier remark (for example why it was downgraded).
        made = replace(finding, blocking=True, note=f"{finding.note} {remark}".strip())
        return Ledger(tuple(made if item.id == finding_id else item for item in self.findings))

    def rule(
        self, finding_id: str, status: str, *, by: str, reason: str, given_up: bool = False
    ) -> "Ledger":
        """A new list with the owner's ruling on a disputed finding. One the team could not close
        (given_up) may be dismissed without a dispute, and so may one that asks the owner."""
        finding = self.get(finding_id)
        if status not in RULING_STATUS.values():
            raise LedgerError(f"A ruling is upheld or dismissed, not {status}")
        closes = given_up and status == "dismissed" and finding.status not in CLOSED
        if closes or finding.asks_owner:
            history = (*finding.history, finding.status)
            moved = replace(finding, status=cast(Status, status), history=history)
        elif finding.status not in ("disputed", "proposed"):
            raise LedgerError(
                f"It is {finding.status}, not disputed, and only disputed findings can be ruled "
                "on. To change the team's decision on it, open a new issue."
            )
        else:
            moved = self.move(finding_id, status).get(finding_id)
        remark = f"{status.capitalize()} by the owner ({by})"
        remark += f": {reason}." if reason else "."
        # The note keeps the harness's earlier remarks, such as a downgrade or "made blocking".
        ruled = replace(moved, note=f"{finding.note} {remark}".strip())
        return Ledger(tuple(ruled if item.id == finding_id else item for item in self.findings))

    def set_root(self, finding_id: str, step: str, *, by: str) -> "Ledger":
        """A new list in which the finding records the step where the mistake was made."""
        finding = self.get(finding_id)
        if step not in ROOT_STEPS:
            raise LedgerError(f"{step} is not a root step. Steps: {', '.join(ROOT_STEPS)}")
        changed = replace(finding, root_step=step, root_set_by=by, root_line="")
        return Ledger(tuple(changed if item.id == finding_id else item for item in self.findings))

    def disputed_ids(self) -> list[str]:
        """The ids of the findings still waiting for the owner's ruling."""
        return [finding.id for finding in self.findings if finding.status == "disputed"]

    def undecided(self) -> list[Finding]:
        """The findings the owner still has to rule on, disputed or not."""
        return [finding for finding in self.findings if finding.waits_for_owner]

    def to_comment(self, project: str) -> str:
        """The ledger as the body of its single PR comment: a marker line that names the project, a
        heading, and the findings as a JSON block. One comment per project, edited in place. When
        that is too big for GitHub, closed findings lose their plain words, then all of them.
        """
        body = _comment_body(project, self.findings)
        if len(body) <= LONGEST_COMMENT:
            return body
        trimmed = [replace(f, plain=None) if f.status in CLOSED else f for f in self.findings]
        body = _comment_body(project, trimmed)
        if len(body) <= LONGEST_COMMENT:
            return body
        return _comment_body(project, [replace(f, plain=None) for f in self.findings])

    @staticmethod
    def from_comment(text: str, *, project: str) -> "Ledger | None":
        """Read the list back from a comment, or None if the comment is not this project's list."""
        if read_ledger(text, project=project) is None:
            return None
        block = JSON_BLOCK.search(text)
        if block is None:
            raise LedgerError("Ledger comment has no JSON block")
        try:
            items: Any = json.loads(block.group(1))
        except json.JSONDecodeError as error:
            raise LedgerError(f"Ledger JSON is broken: {error}") from error
        if not isinstance(items, list):
            raise LedgerError("Ledger JSON must be a list of findings")
        ledger = Ledger()
        for item in cast(list[Any], items):
            if not isinstance(item, dict):
                raise LedgerError("Each ledger entry must be an object")
            ledger = ledger.add(Finding.from_dict(cast(dict[str, Any], item)))
        return ledger


def _comment_body(project: str, findings: Sequence[Finding]) -> str:
    """The list's comment: the marker line, the heading and the findings as JSON."""
    data = [finding.as_data() for finding in findings]
    return (
        f"<!-- harness-ledger v1 project={project} -->\n"
        "**Finding ledger** (kept by the harness; do not edit by hand)\n\n"
        f"```json\n{json.dumps(data, indent=1)}\n```"
    )


class CommentStore(Protocol):
    """Reads and writes the comments of a PR."""

    def list_comments(self, pr: int) -> list[tuple[int, str]]:
        """Every comment on the PR as (comment id, body)."""
        ...

    def create_comment(self, pr: int, body: str) -> int:
        """Post a new comment on the PR and return its id."""
        ...

    def update_comment(self, comment_id: int, body: str) -> None:
        """Replace the body of an existing comment."""
        ...


def ledger_comment_id(store: CommentStore, *, pr: int, project: str) -> int | None:
    """The id of the PR's findings list comment for this project, or None when there is none."""
    for comment_id, text in store.list_comments(pr):
        if read_ledger(text, project=project) is not None:
            return comment_id
    return None


def save_ledger(store: CommentStore, *, pr: int, ledger: Ledger, project: str) -> None:
    """Update the PR's ledger comment for this project, or create it once if there is none."""
    body = ledger.to_comment(project)
    for comment_id, text in store.list_comments(pr):
        if read_ledger(text, project=project) is not None:
            store.update_comment(comment_id, body)
            return
    store.create_comment(pr, body)
