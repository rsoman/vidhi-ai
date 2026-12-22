"""Finding ledger.

One record per finding, kept as a JSON block in a single PR comment that only the harness edits.
Agents change it only through these functions, which check the schema and the allowed status
moves. A Ledger is immutable: every change returns a new Ledger, so a refused change leaves the
old one exactly as it was.
"""

import json
import re
from dataclasses import MISSING, asdict, dataclass, fields, replace
from itertools import pairwise
from typing import Any, Literal, Protocol, cast

from vidhi.core.commands import BLOCK, DISMISS, FINDING_ID, UPHOLD
from vidhi.core.markers import read_ledger
from vidhi.core.root_steps import BY_APPROVER, BY_REVIEWER, ROOT_STEPS, clean_root_step

Status = Literal["open", "accepted", "deferred", "disputed", "upheld", "dismissed", "resolved"]

# Allowed status moves. Statuses missing on the left are final.
MOVES: dict[str, frozenset[str]] = {
    "open": frozenset({"accepted", "deferred", "disputed"}),
    "disputed": frozenset({"upheld", "dismissed"}),
    "accepted": frozenset({"resolved"}),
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
RULING_ID = re.compile(r"[\s,]*([RTQ]\d+)\b")
# What each command does to a disputed finding.
RULING_STATUS = {UPHOLD.word[1:]: "upheld", DISMISS.word[1:]: "dismissed"}
# Statuses a finding cannot be made blocking from: closed for good, so the owner raises a new
# finding instead. deferred is final too, and a deferred finding may not block (move()).
CLOSED = ("resolved", "dismissed", "deferred")
# The JSON block of a ledger comment. \r?\n because a comment saved from the GitHub web editor
# can come back with Windows line endings.
JSON_BLOCK = re.compile(r"```json\r?\n(.*?)\r?\n```", re.DOTALL)


class LedgerError(Exception):
    """A change the ledger refuses."""


@dataclass(frozen=True)
class Ruling:
    """One `/uphold` or `/dismiss` comment, read: the status it asks for (upheld or dismissed),
    the finding ids it names in order without repeats, and the owner's reason (the text after the
    last id, "" when there is none)."""

    status: str
    ids: tuple[str, ...]
    reason: str


def parse_ruling(body: str) -> Ruling | None:
    """The ruling in a comment, or None when the comment does not start with /uphold or /dismiss.

    Why the first words only: "I will /uphold R3 tomorrow" must not rule, the same rule as the gate
    comments and `block R3`.

    How:
    1. match the command at the start; "/upholding" or "/uphold-x" is not the command;
    2. take ids one by one from the start of the rest, each after spaces or commas, so "R3 R5" and
       "R3, R5" both work; an id named twice counts once;
    3. the rest is the reason, with spaces and a leading ":" or "-" taken off.
    A command with no id gives an empty ids tuple; the caller says how to write one.
    """
    match = RULING_COMMAND.match(body)
    if match is None:
        return None
    rest = match.group(2)
    ids: list[str] = []
    position = 0
    while (found := RULING_ID.match(rest, position)) is not None:
        if found.group(1) not in ids:
            ids.append(found.group(1))
        position = found.end()
    reason = rest[position:].strip().lstrip(":-").strip()
    return Ruling(status=RULING_STATUS[match.group(1)], ids=tuple(ids), reason=reason)


@dataclass(frozen=True)
class Finding:
    """One reviewer, QA or test-review finding, as the ledger stores it.

    id is R1, T1 or Q1 (review, test review, QA). rule cites the B rule, spec AC or ADR the finding
    rests on; without one it cannot block (see evidence.admit). file, line_start and line_end locate
    it, so a later round can tell whether the fixes touched it. bug and repro mark a claimed bug and
    its concrete input or failing test. status moves only along MOVES; reply is the engineer's
    answer and note the harness's own remarks (such as why it was downgraded).
    """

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
    # Earlier statuses, oldest first, so the metrics can tell an upheld-then-resolved finding from
    # one resolved without a dispute.
    history: tuple[str, ...] = ()
    # The step where the mistake behind the finding was made, and who named it (reviewer or
    # approver). A finding saved before these existed reads as unknown, named by the reviewer.
    root_step: str = "unknown"
    root_set_by: str = BY_REVIEWER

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
    "history": (tuple,),
    "root_step": (str,),
    "root_set_by": (str,),
}


def _check_path(finding: Finding) -> None:
    """Refuse a history that no sequence of allowed moves could have made.

    Why: the metrics and the export read the owner's decisions (upheld, dismissed) from the
    path, so a path that skips the dispute must not read as one. How: the path starts at "open"
    and every step from one status to the next must be in MOVES; the last step leads to the
    current status. An entry with no history at all was written before history existed and is
    read as it is. This checks that the path is possible, not who made it (see the export's
    known limits).
    """
    if not finding.history:
        return
    path = (*finding.history, finding.status)
    legal = path[0] == "open" and all(
        after in MOVES.get(before, frozenset()) for before, after in pairwise(path)
    )
    if not legal:
        raise LedgerError(
            f"{finding.id}: history {' > '.join(path)} is not a path of allowed moves"
        )


def _check_types(finding: Finding) -> None:
    """Refuse a finding whose fields have the wrong type or an impossible value.

    Why by hand: the JSON comes from an agent and from a PR comment anyone with access could edit,
    so the ledger never trusts it. bool is tested separately because in Python True is also an int,
    so `round: true` would otherwise pass as round 1.
    """
    for name, allowed in FIELD_TYPES.items():
        value: object = getattr(finding, name)
        wrong_bool = isinstance(value, bool) and bool not in allowed
        if wrong_bool or not isinstance(value, allowed):
            raise LedgerError(f"Finding field {name} has the wrong type: {value!r}")
    if not re.fullmatch(r"[RTQ]\d+", finding.id):
        raise LedgerError(f"Finding id must look like R1, T1 or Q1, got {finding.id!r}")
    if finding.confidence not in ("high", "low"):
        raise LedgerError(f"{finding.id}: confidence must be high or low")
    if finding.status not in (*MOVES, "deferred", "dismissed", "resolved"):
        raise LedgerError(f"{finding.id}: unknown status {finding.status!r}")
    history = cast(tuple[object, ...], finding.history)
    if any(not isinstance(item, str) for item in history):
        raise LedgerError(f"{finding.id}: history must list statuses as text")
    _check_path(finding)
    if finding.root_step not in ROOT_STEPS or finding.root_set_by not in (BY_REVIEWER, BY_APPROVER):
        raise LedgerError(f"{finding.id}: root step or who set it is not one of the allowed values")
    if finding.round < 1:
        raise LedgerError(f"{finding.id}: round must be a whole number from 1")
    _check_lines(finding)


def _check_lines(finding: Finding) -> None:
    """Refuse a line range that cannot exist.

    Why: matches_resolved compares line ranges to spot a resolved problem coming back, so a range
    such as 5 to 4, or an end without a start, would make that check silently wrong.

    How: no lines at all is fine (a file-level finding); otherwise line_start is from 1, and
    line_end, when given, is not before line_start. line_end alone is refused.
    """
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
        """The finding with this id, or LedgerError listing the ids still open to a move (so an
        agent or the owner who mistypes an id sees the right ones).

        "Open" here means any status that can still move (a key of MOVES); final ones such as
        deferred or resolved are left out of the list, because nobody can act on them.
        """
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
        """A new ledger with one finding moved to a new status.

        How: the move must be listed in MOVES (so a dismissed finding can never come back as
        resolved); only non-blocking findings may be deferred; and a bug finding is resolved only
        when the caller says the regression check passed (a test that failed before the fix and
        passes after it, see loopstop.check_regression). The engineer's reply is kept unless a new
        one is given.
        """
        finding = self.get(finding_id)
        if status not in MOVES.get(finding.status, frozenset()):
            raise LedgerError(f"{finding_id} cannot move from {finding.status} to {status}")
        if status == "deferred" and finding.blocking:
            raise LedgerError(f"Only non-blocking findings can be deferred; {finding_id} blocks")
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

    def make_blocking(self, finding_id: str, *, by: str) -> "Ledger":
        """A new ledger in which the finding blocks, raised by the owner.

        Why: the evidence check can show a real problem as non-blocking (low confidence, untouched
        code); the owner's word overrides it, and the finding then goes through the loop like any
        blocking one.

        How: get() finds the finding, or raises LedgerError listing the open ids; a resolved,
        dismissed or deferred finding is refused, so a closed finding is never revived (the owner
        raises a new one); otherwise blocking becomes True and the note says which approver did it.
        Making an already blocking finding blocking again changes nothing.
        """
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

    def rule(self, finding_id: str, status: str, *, by: str, reason: str) -> "Ledger":
        """A new ledger with the owner's ruling on one disputed finding.

        Why its own method: only a disputed finding can be ruled on, and the reply to the owner
        must say so in words they can act on, which move()'s general refusal does not.

        How: get() finds the finding (or raises LedgerError); a status other than upheld or
        dismissed is refused; a finding that is not disputed is refused with its current status and
        the pointer to a new issue; otherwise move() makes the change, so the history records the
        dispute for the metrics and the export, and the note gains "Upheld by the owner (<login>)"
        with the reason, when there is one, after a colon.
        """
        finding = self.get(finding_id)
        if status not in RULING_STATUS.values():
            raise LedgerError(f"A ruling is upheld or dismissed, not {status}")
        if finding.status != "disputed":
            raise LedgerError(
                f"It is {finding.status}, not disputed, and only disputed findings can be ruled "
                "on. To change the team's decision on it, open a new issue."
            )
        moved = self.move(finding_id, status).get(finding_id)
        remark = f"{status.capitalize()} by the owner ({by})"
        remark += f": {reason}." if reason else "."
        # The note keeps the harness's earlier remarks, such as a downgrade or "made blocking".
        ruled = replace(moved, note=f"{finding.note} {remark}".strip())
        return Ledger(tuple(ruled if item.id == finding_id else item for item in self.findings))

    def set_root(self, finding_id: str, step: str, *, by: str) -> "Ledger":
        """A new ledger in which the finding has this root step, named by `by`.

        Nothing else about the finding changes, and its status does not matter.
        """
        finding = self.get(finding_id)
        if step not in ROOT_STEPS:
            raise LedgerError(f"{step} is not a root step. Steps: {', '.join(ROOT_STEPS)}")
        changed = replace(finding, root_step=step, root_set_by=by)
        return Ledger(tuple(changed if item.id == finding_id else item for item in self.findings))

    def disputed_ids(self) -> list[str]:
        """The ids of the findings still waiting on the owner's ruling, in ledger order.

        Why: an open dispute keeps the PR showing as disputed, refuses marking it ready and holds
        back the fix round; an unknown id's reply lists them.
        """
        return [finding.id for finding in self.findings if finding.status == "disputed"]

    def to_comment(self, project: str) -> str:
        """The ledger as the body of its single PR comment: a marker line that names the project, a
        heading, and the findings as a JSON block. One comment per project, edited in place.
        """
        data = [asdict(finding) for finding in self.findings]
        return (
            f"<!-- harness-ledger v1 project={project} -->\n"
            "**Finding ledger** (kept by the harness; do not edit by hand)\n\n"
            f"```json\n{json.dumps(data, indent=1)}\n```"
        )

    @staticmethod
    def from_comment(text: str, *, project: str) -> "Ledger | None":
        """The ledger read back from a comment body, or None if the comment is not this project's
        ledger.

        Every entry goes through Finding.from_dict and add, so a hand-edited or broken comment fails
        with a clear LedgerError instead of feeding bad data to the loop.
        """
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


class CommentStore(Protocol):
    """Reads and writes a PR's comments (GitHub in real use, a fake in tests).

    A Protocol is a structural interface, like a TypeScript interface: any object with these three
    methods fits, without inheriting from this class.
    """

    def list_comments(self, pr: int) -> list[tuple[int, str]]:
        """Every comment on the PR as (comment id, body)."""
        ...

    def create_comment(self, pr: int, body: str) -> int:
        """Post a new comment on the PR and return its id."""
        ...

    def update_comment(self, comment_id: int, body: str) -> None:
        """Replace the body of an existing comment."""
        ...


def save_ledger(store: CommentStore, *, pr: int, ledger: Ledger, project: str) -> None:
    """Update the PR's ledger comment for this project, or create it once if there is none."""
    body = ledger.to_comment(project)
    for comment_id, text in store.list_comments(pr):
        if read_ledger(text, project=project) is not None:
            store.update_comment(comment_id, body)
            return
    store.create_comment(pr, body)
