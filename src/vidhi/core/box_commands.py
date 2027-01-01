"""The commands the team's container may ask the harness to run outside it."""

import base64
import binascii
import json
import re
from dataclasses import dataclass
from typing import Any, cast

# Each program the team needs GitHub for, its module, and which of its commands may be asked for.
# An empty list means the program has no commands to choose from.
PROGRAMS: dict[str, tuple[str, tuple[str, ...]]] = {
    "harness-github": (
        "vidhi.cli.github",
        (
            *("read", "search", "comment", "edit-comment", "review-comment"),
            *("push", "open", "describe", "label", "plan-problem", "plan-gap", "suggest-rule"),
        ),
    ),
    "harness-ledger": (
        "vidhi.cli.ledger",
        ("show", "add", "move", "check", "ready", "security", "hold"),
    ),
    "harness-issue": ("vidhi.cli.issue", ("create",)),
    "harness-questions": ("vidhi.cli.questions", ("ask", "answered")),
    "harness-test-dispute": ("vidhi.cli.test_dispute", ()),
    "harness-new-tests": ("vidhi.cli.new_tests", ("check",)),
    "harness-explanations": ("vidhi.cli.explanations", ("check",)),
    "harness-architecture-review": ("vidhi.cli.architecture_review", ("draft",)),
}
# The engineer's own checks, which judge committed work only.
EARLY_CHECKS = {("harness-new-tests", "check"), ("harness-explanations", "check")}
# Commands that read the team's commits, and commands that read a text from standard input.
NEEDS_COMMITS = {
    ("harness-github", "push"),
    ("harness-new-tests", "check"),
    ("harness-explanations", "check"),
} | {("harness-ledger", name) for name in ("add", "move", "check")}
TAKES_INPUT = {
    ("harness-github", name)
    for name in ("comment", "edit-comment", "review-comment", "open", "describe")
} | {
    ("harness-github", "plan-problem"),
    ("harness-github", "plan-gap"),
    ("harness-github", "suggest-rule"),
    ("harness-ledger", "add"),
    ("harness-issue", "create"),
    ("harness-questions", "ask"),
    ("harness-architecture-review", "draft"),
}
# The largest bundle one command may carry: the proxy takes 32 MB, and it is sent as text.
BUNDLE_SENT_LIMIT = 23 * 1024 * 1024
COMMIT = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
# A branch name git takes as a name: never an option, and none of the marks it reads otherwise.
BRANCH = re.compile(r"(?!-)[^\s~^:?*\[\\\x00-\x1f\x7f]+")


@dataclass(frozen=True)
class BoxCall:
    """One command asked for, with the text it reads and the container's commits."""

    program: str
    args: tuple[str, ...]
    input: str
    branch: str
    head: str
    bundle: bytes


@dataclass(frozen=True)
class BoxAnswer:
    """What the command said and how it ended."""

    code: int
    out: str
    err: str


def parse_call(body: bytes) -> BoxCall | None:
    """The request the container sent, or None when it is not of the expected shape."""
    try:
        data: Any = json.loads(body)
        if not isinstance(data, dict):
            return None
        sent = cast("dict[str, Any]", data)
        texts = [sent[name] for name in ("program", "input", "branch", "head", "bundle")]
        args = sent["args"]
        if not isinstance(args, list) or not all(isinstance(text, str) for text in texts):
            return None
        words = cast("list[Any]", args)
        if not all(isinstance(word, str) and "\0" not in word for word in words):
            return None
        program, text, branch, head, bundle = cast("list[str]", texts)
        if (head and not COMMIT.fullmatch(head)) or (branch and not BRANCH.fullmatch(branch)):
            return None
        commits = base64.b64decode(bundle, validate=True)
    except (ValueError, KeyError, RecursionError, binascii.Error):
        return None
    return BoxCall(program, tuple(words), text, branch, head, commits)


def command_refusal(call: BoxCall) -> str:
    """Why a command is not run outside the container, or "" when it may be."""
    known = PROGRAMS.get(call.program)
    if known and (not known[1] or (call.args[:1] and call.args[0] in known[1])):
        return ""
    return "Refused a command the harness does not run for the container."


def runs_outside(program: str, args: tuple[str, ...]) -> bool:
    """Whether a command the team runs has to leave the container. One that only reads the team's
    files runs inside."""
    return not command_refusal(BoxCall(program, args, "", "", "", b""))


def command_key(program: str, args: tuple[str, ...]) -> tuple[str, str]:
    """The program and its command, as the lists above name them."""
    return (program, args[0] if args else "")


def takes_input(program: str, args: tuple[str, ...]) -> bool:
    """Whether the command reads a text from standard input."""
    return program == "harness-test-dispute" or command_key(program, args) in TAKES_INPUT
