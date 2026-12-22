"""Which GitHub events start the pipeline."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, cast

from vidhi.core.commands import (
    APPROVE_DESIGN,
    APPROVE_PLAN,
    APPROVE_SPEC,
    FIX,
    REVISE_PLAN,
    is_command,
)
from vidhi.core.github import Comment
from vidhi.core.ledger import parse_ruling

# The label an approver puts on an issue to start the pipeline.
READY = "ready"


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
    whole_line = (APPROVE_SPEC, APPROVE_DESIGN, APPROVE_PLAN, REVISE_PLAN)
    if any(is_command(body, command.word) for command in whole_line):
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
