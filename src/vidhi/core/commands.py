"""Every command an approver can give on a PR or issue, in one table.

Why one table: a command is read in several places (the gates, the ledger, the test guard, the
metrics) and must be blocked for every team role in the tool guard, because in an approver's own
session Claude posts under the approver's login. When each place kept its own spelling, a new
command could be read by the gates and still be postable by a role. The guard's pattern is built
from this table, so adding a command here blocks it for the team too.

What the table does not do: each place still reads its command its own way (whole first line,
first word, or command then finding ids), because those rules are part of today's behaviour. The
table names the command and where it is acted on, so a reader finds all of them in one place.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class OwnerCommand:
    """One approver command: how it is written, whether finding ids follow, and what it does.

    word is the command as the approver types it ("/approve-spec", "block"); takes_ids says
    whether finding ids such as R3 follow it; meaning says in plain words what it does and which
    part of the harness acts on it.
    """

    word: str
    takes_ids: bool
    meaning: str


APPROVE_SPEC = OwnerCommand(
    "/approve-spec", False, "Passes the spec gate, so the tests step may start (the gates)."
)
APPROVE_DESIGN = OwnerCommand(
    "/approve-design",
    False,
    "Passes the design gate, so tests may start on a spec that changes screens (the gates).",
)
APPROVE_PLAN = OwnerCommand(
    "/approve-plan",
    False,
    "Passes the plan gate, so tests may start (the gates).",
)
REVISE_PLAN = OwnerCommand(
    "/revise-plan",
    False,
    "Asks the engineer to answer the lines below it and revise the plan (the pipeline).",
)
FIX = OwnerCommand(
    "/fix", False, "Allows one more fix round after the loop hit its round cap (the gates)."
)
UPHOLD = OwnerCommand(
    "/uphold", True, "Rules a disputed finding valid, so it is fixed (the ledger)."
)
DISMISS = OwnerCommand(
    "/dismiss", True, "Rules a disputed finding invalid, so it is closed (the ledger)."
)
ALLOW_TEST_CHANGE = OwnerCommand(
    "/allow-test-change", False, "Lets an AI-built PR change frozen tests (the test guard)."
)
ALLOW_PROTECTED_CHANGE = OwnerCommand(
    "/allow-protected-change",
    False,
    "Lets an AI-built PR change the project's protected paths (the test guard).",
)
RAISE = OwnerCommand(
    "/raise",
    False,
    "Turns findings of an architecture report into issues, as in /raise A2 A5 (the review).",
)
CREATE = OwnerCommand(
    "/create",
    False,
    "Creates the issue from the draft of an interview on GitHub, and closes the interview issue "
    "(the interview).",
)
ROOT = OwnerCommand(
    "/root",
    True,
    "Changes the root step of a finding, as in /root R3 plan (the ledger).",
)
BLOCK = OwnerCommand("block", True, "Makes a finding blocking (the ledger).")
VALID = OwnerCommand("valid", True, "The owner's verdict that a finding was right (the metrics).")
INVALID = OwnerCommand(
    "invalid", True, "The owner's verdict that a finding was wrong (the metrics)."
)

OWNER_COMMANDS: tuple[OwnerCommand, ...] = (
    APPROVE_SPEC,
    APPROVE_DESIGN,
    APPROVE_PLAN,
    REVISE_PLAN,
    FIX,
    UPHOLD,
    DISMISS,
    ALLOW_TEST_CHANGE,
    ALLOW_PROTECTED_CHANGE,
    RAISE,
    CREATE,
    ROOT,
    BLOCK,
    VALID,
    INVALID,
)

# A finding id: R for review, T for test review, Q for QA, then its number.
FINDING_ID = r"[RTQ]\d+"


def is_command(body: str, command: str) -> bool:
    """Whether the comment's first line is exactly this command, spaces around it aside.

    Why the whole first line: "I will /approve-spec tomorrow" must not pass a gate, and a command
    followed by a note on later lines still counts.
    """
    lines = body.strip().splitlines()
    return bool(lines) and lines[0].strip() == command


def owner_command_pattern() -> re.Pattern[str]:
    """The pattern that finds any approver command anywhere in a text, for the tool guard.

    How:
    1. slash commands: the slash must not follow a letter, digit, slash, dot or dash, so paths
       such as src/fix are not commands; any /allow-... is caught too, so a permission added later
       is blocked before it is listed here;
    2. word commands (block, valid, invalid) count only when a finding id follows, so "unblock"
       or "a valid point" are not commands.
    """
    slash = "|".join(re.escape(c.word[1:]) for c in OWNER_COMMANDS if c.word.startswith("/"))
    words = "|".join(re.escape(c.word) for c in OWNER_COMMANDS if not c.word.startswith("/"))
    return re.compile(rf"(?<![\w/.-])/(?:{slash}|allow-[a-z-]+)\b|\b(?:{words})\s+{FINDING_ID}\b")
