"""Every command an approver can give on a PR or issue. The tool guard builds its block list from
this table, so a new command is blocked for the team too.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class OwnerCommand:
    """One approver command: how it is typed, whether finding ids follow it, and what it does."""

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
RUN_NEXT = OwnerCommand(
    "/run-next",
    False,
    "Carries on a stopped pipeline, reading the lines below it as answers (the pipeline).",
)
FIX = OwnerCommand(
    "/fix",
    False,
    "Allows one more fix round after the loop hit its round cap; the lines below it go to the "
    "engineer (the gates).",
)
DEFER = OwnerCommand(
    "/defer", True, "Puts a finding off: the harness opens an issue for it (the ledger)."
)
UPHOLD = OwnerCommand(
    "/uphold",
    True,
    "Rules a finding valid that is disputed or asks the owner, so it is fixed (the ledger).",
)
DISMISS = OwnerCommand(
    "/dismiss", True, "Closes a finding that is disputed or asks the owner (the ledger)."
)
WALKTHROUGH = OwnerCommand(
    "/walkthrough", False, "Asks for an explanation of the PR's latest commit (the pipeline)."
)
ALLOW_TEST_CHANGE = OwnerCommand(
    "/allow-test-change",
    False,
    "Lets an AI-built PR change frozen tests (the test guard). After a test dispute it covers "
    "the disputed files; add the word all for every frozen test.",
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
    "Puts the draft of an interview on GitHub onto the interview issue (the interview).",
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
ADD_RULE = OwnerCommand(
    "/add-rule",
    False,
    "Opens a pull request that adds one blocking rule, as in /add-rule python <rule> (the rules).",
)

OWNER_COMMANDS: tuple[OwnerCommand, ...] = (
    APPROVE_SPEC,
    APPROVE_DESIGN,
    APPROVE_PLAN,
    REVISE_PLAN,
    RUN_NEXT,
    FIX,
    DEFER,
    UPHOLD,
    DISMISS,
    WALKTHROUGH,
    ALLOW_TEST_CHANGE,
    ALLOW_PROTECTED_CHANGE,
    RAISE,
    CREATE,
    ROOT,
    BLOCK,
    VALID,
    INVALID,
    ADD_RULE,
)

# A finding id: a letter for the step that found it, then its number. Q is the letter QA used
# before; findings on older PRs still have it.
FINDING_ID = r"[PRTSDQ]\d+"
# The commands that take the team's answers, on the same line or below.
WITH_ANSWERS = frozenset({RUN_NEXT.word, REVISE_PLAN.word})
# The commands that may have more words after them on the first line.
WITH_WORDS = WITH_ANSWERS | {ADD_RULE.word}


def is_command(body: str, command: str) -> bool:
    """Whether the first line of the comment is this command. Only a command that takes answers or a
    rule may have more words after it."""
    lines = body.strip().splitlines()
    if not lines:
        return False
    first = lines[0].strip()
    return first == command or (command in WITH_WORDS and first.split()[0] == command)


def owner_command_pattern() -> re.Pattern[str]:
    """The pattern the tool guard uses to find an approver command anywhere in a text. A file path
    such as src/fix or a phrase such as "a valid point" is not one.
    """
    slash = "|".join(re.escape(c.word[1:]) for c in OWNER_COMMANDS if c.word.startswith("/"))
    words = "|".join(re.escape(c.word) for c in OWNER_COMMANDS if not c.word.startswith("/"))
    return re.compile(rf"(?<![\w/.-])/(?:{slash}|allow-[a-z-]+)\b|\b(?:{words})\s+{FINDING_ID}\b")
