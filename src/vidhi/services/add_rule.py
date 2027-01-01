"""An approver's /add-rule: one blocking line, added through a small pull request."""

import re
from dataclasses import dataclass
from pathlib import Path

from vidhi.core.commands import ADD_RULE, is_command
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub, GitHubError
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.project import Project
from vidhi.core.rule_github import RuleGitHub
from vidhi.core.rule_request import RuleRequest, read_request, rule_name, target_file
from vidhi.core.rules import PROJECT_RULES
from vidhi.core.team_github import text_refusal
from vidhi.core.team_message import your_turn
from vidhi.services.team_post import post_team


@dataclass(frozen=True)
class _Change:
    """The file to write, its new text, and the default branch it starts from."""

    path: str
    text: str
    base: str
    head: str


def add_rule(
    context: PrContext[RuleGitHub], number: int, comment: Comment, *, generic_dir: Path
) -> Outcome:
    """Act on a comment on an issue or pull request. Only an approver's /add-rule does anything,
    and every answer is one reply there."""
    outcome = Outcome()
    if not is_command(comment.body, ADD_RULE.word):
        outcome.say("This comment asks for no rule.")
        return outcome
    if not is_approver_comment(comment, context.approvers):
        why = not_approver_reason(comment)
        reply = f"`{ADD_RULE.word}` from {comment.author} was ignored: {why}."
    else:
        reply = _answer(context, number, comment, generic_dir)
    post_team(context.github, number, your_turn(reply))
    outcome.say(reply)
    return outcome


def _answer(
    context: PrContext[RuleGitHub], number: int, comment: Comment, generic_dir: Path
) -> str:
    """Add the rule and say how it went."""
    request = read_request(comment.body, context.project.stack)
    if isinstance(request, str):
        return f"The rule was not added: {request}"
    # The checkout is the default branch, so it can say which file to name if GitHub cannot.
    own = context.project.root / PROJECT_RULES / rule_name(request.technology)
    path = _path(request, replaced=own.is_file(), generic_dir=generic_dir)
    try:
        pulls = context.github.open_rule_pulls()
        for other, branch in pulls:
            if branch == request.branch:
                return f"The rule was not added: it already waits in #{other}."
        change = _change(context.github, request, generic_dir)
        if change is None:
            return "The rule was not added: it is already there."
        path = change.path
        # Two open pull requests changing one file could not both be merged as they are.
        for other, _ in pulls:
            if path in context.github.changed_files(other):
                return (
                    f"The rule was not added: #{other} already changes `{path}`. "
                    "Merge or close it, then post this again."
                )
        opened = _open_pull(context.github, number, comment.author, request, change)
    except GitHubError as error:
        return _by_hand(error, request, path)
    return f"Rule added in #{opened}. Merge it to make it count."


def _path(request: RuleRequest, *, replaced: bool, generic_dir: Path) -> str:
    """The repository path of the file that gets the line."""
    generic = (generic_dir / rule_name(request.technology)).is_file()
    name = target_file(request.technology, replaced=replaced, generic=generic)
    return f"{PROJECT_RULES}/{name}"


def _change(github: RuleGitHub, request: RuleRequest, generic_dir: Path) -> _Change | None:
    """The new text of the rule file on the default branch, or None when the rule is there."""
    base = github.default_branch()
    head = github.branch_head(base)
    name = rule_name(request.technology)
    replaced = github.file_text(f"{PROJECT_RULES}/{name}", head) is not None
    path = _path(request, replaced=replaced, generic_dir=generic_dir)
    old = github.file_text(path, head) or ""
    generic = generic_dir / name
    shipped = generic.read_text("utf-8") if generic.is_file() and not replaced else ""
    if _holds(old, request.text) or _holds(shipped, request.text):
        return None
    if old and not old.endswith("\n"):
        old += "\n"
    return _Change(path, f"{old}{request.line}\n", base, head)


def _holds(rules: str, text: str) -> bool:
    """Whether a rule file already says exactly this, blocking or not. A rule may go on over
    indented lines."""
    joined = re.sub(r"\n[ \t]+(?![-*])", " ", rules)
    lines = (line.strip() for line in joined.splitlines())
    return any(line in (f"- **B** {text}", f"- **N** {text}") for line in lines)


def _open_pull(
    github: RuleGitHub, number: int, author: str, request: RuleRequest, change: _Change
) -> int:
    """Commit the file on a new branch and open the pull request. Neither the title nor the commit
    holds the rule's words, so they cannot close an issue or name a person."""
    github.create_branch(request.branch, change.head)
    title = f"Add a rule for {request.technology}"
    github.commit_files(request.branch, change.head, {change.path: change.text}, title)
    body = f"Added by `{ADD_RULE.word}` from {author} on #{number}. Merge it to make it count."
    return github.create_pull(title, body, request.branch, change.base, draft=False)


def _by_hand(error: GitHubError, request: RuleRequest, path: str) -> str:
    """Say why it failed, and show what to add by hand."""
    return (
        f"The rule was not added: {error}. Add this line to `{path}` yourself:\n\n"
        f"```\n{request.line}\n```"
    )


def suggest_rule(
    project: Project, github: GitHub, number: int, technology: str, text: str
) -> Outcome:
    """Post the line an approver can post to keep a correction. The command is never the first
    line, so the suggestion itself does nothing."""
    command = f"{ADD_RULE.word} {technology} {text.strip()}"
    request = read_request(command, project.stack)
    refusal = request if isinstance(request, str) else text_refusal(request.text)
    outcome = Outcome()
    if refusal:
        outcome.warn(refusal)
        outcome.code = 1
        return outcome
    message = f"To keep this as a rule for later work, post this comment:\n\n```\n{command}\n```"
    post_team(github, number, your_turn(message))
    outcome.say(f"Suggested the rule on #{number}.")
    return outcome
