"""Which GitHub events start the pipeline."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, cast

from vidhi.core.commands import (
    ALLOW_TEST_CHANGE,
    APPROVE_DESIGN,
    APPROVE_PLAN,
    APPROVE_SPEC,
    DEFER,
    FIX,
    REVISE_PLAN,
    RUN_NEXT,
    WALKTHROUGH,
    is_command,
)
from vidhi.core.github import Comment
from vidhi.core.ledger import parse_ruling

# The label an approver puts on an issue to start the pipeline.
READY = "ready"


@dataclass(frozen=True)
class Trigger:
    """An event that may start work: "ready" (an issue was labelled), "gate" (a gate comment on a
    PR), "next" (a request to carry on) or "walkthrough" (a request to explain a PR), with the
    number and the comment.
    For a label, comment holds only who did it."""

    kind: str
    number: int
    comment: Comment
    on_pr: bool = False


def is_gate_comment(body: str) -> bool:
    """Whether a comment is one of the commands the pipeline continues on, written the way the
    gates and the ledger read it."""
    whole_line = (APPROVE_SPEC, APPROVE_DESIGN, APPROVE_PLAN, REVISE_PLAN)
    if any(is_command(body, command.word) for command in whole_line):
        return True
    if body.split(maxsplit=1)[:1] in ([ALLOW_TEST_CHANGE.word], [DEFER.word]):
        return True
    return is_command(body, FIX.word) or parse_ruling(body) is not None


def read_trigger(event_name: str, event: Mapping[str, Any]) -> Trigger | None:
    """What a GitHub event starts, or None. The caller checks who sent it."""
    issue = cast(dict[str, Any], event.get("issue") or {})
    action = str(event.get("action", ""))
    if event_name == "issues" and action == "labeled":
        label = cast(dict[str, Any], event.get("label") or {})
        if label.get("name") != READY:
            return None
        sender = cast(dict[str, Any], event.get("sender") or {})
        who = Comment(0, "", str(sender.get("login", "")))
        return Trigger("ready", int(issue["number"]), who)
    if event_name != "issue_comment" or action != "created":
        return None
    data = cast(dict[str, Any], event.get("comment") or {})
    body = str(data.get("body") or "")
    on_pr = "pull_request" in issue
    if is_command(body, RUN_NEXT.word):
        kind = "next"
    elif is_command(body, WALKTHROUGH.word):
        kind = "walkthrough"
    elif on_pr and is_gate_comment(body):
        kind = "gate"
    else:
        return None
    user = cast(dict[str, Any], data.get("user") or {})
    comment = Comment(int(data["id"]), body, str(user.get("login", "")))
    return Trigger(kind, int(issue["number"]), comment, on_pr)
