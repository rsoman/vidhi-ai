"""Decides whether a role may make a tool call (plan "Guardrails", spec 002 AC29).

Rules, in order:
1. No role (the owner's own session): everything is allowed.
2. Tools that only read are always allowed.
3. An unknown role may not write at all.
4. File writes must stay inside the role's areas, never in a forbidden or owner-only path.
   Outside the repository only the system temp folder is allowed (QA's scratch scripts).
5. Shell commands are checked, best effort, for writes into forbidden paths. CI's test guard
   and the owner's review are the backstop.
6. No role approves or merges a pull request, or pushes to the default branch (spec 002 AC24,
   ADR 0001 section 6). The branch ruleset is the backstop.
"""

import re
import shlex
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vidhi.paths import matches
from vidhi.project import Project

FILE_WRITE_TOOLS = {
    "Write": "file_path",
    "Edit": "file_path",
    "MultiEdit": "file_path",
    "NotebookEdit": "notebook_path",
}
# Commands that only read: they may name protected paths but not redirect into them.
READ_ONLY = {
    "cat",
    "head",
    "tail",
    "less",
    "more",
    "grep",
    "rg",
    "ls",
    "wc",
    "diff",
    "file",
    "stat",
    "tree",
    "echo",
    "printf",
    "pwd",
}
# Programs that run inline code given with -c or -e.
INTERPRETERS = {"python", "python3", "bash", "sh", "zsh", "node", "perl", "ruby"}
# Command separators: && || ; | & and newlines, except the & and | inside >&, >| and &>.
SEGMENT = re.compile(r"&&|\|\||;|(?<![>&])\||(?<!>)&(?!>)|\n")
# Command substitution runs a hidden command anywhere in a line: always blocked.
SUBSTITUTION = re.compile(r"\$\(|`")
# Merge and approve through the API: PUT .../pulls/N/merge, or a review with event=APPROVE.
API_MERGE = re.compile(r"pulls/\d+/merge\b")
API_APPROVE = re.compile(r"\bevent=APPROVE\b", re.IGNORECASE)
DEFAULT_BRANCHES = {"main", "master"}
# Redirects: >, >>, 2>, >&, >|, &>, &>>. The & and | inside them are not separators (SEGMENT).
REDIRECT = re.compile(r"(?:^|[^<0-9&>])(?:&>>?|\d*>>?[&|]?)\s*('[^']*'|\"[^\"]*\"|[^\s;&|]+)")


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str = ""


ALLOW = Decision(allowed=True)


def decide(
    role: str | None, tool_name: str, tool_input: dict[str, Any], project: Project
) -> Decision:
    if role is None:
        return ALLOW
    if tool_name in FILE_WRITE_TOOLS:
        target = tool_input.get(FILE_WRITE_TOOLS[tool_name])
        if not isinstance(target, str) or not target:
            return Decision(False, f"{tool_name} call has no file path.")
        return _check_write(role, Path(target), project)
    if tool_name == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            return Decision(False, "Bash call has no command.")
        return _check_command(role, command, project)
    return ALLOW


def _check_write(role: str, target: Path, project: Project) -> Decision:
    if role not in project.role_writes:
        return Decision(False, f"Unknown role '{role}': writes are blocked.")
    relative = _relative(target, project.root)
    if relative is None:
        if _inside(target, Path(tempfile.gettempdir())):
            return ALLOW
        return Decision(False, f"{role} may not write outside the repository: {target}")
    forbidden = matches(relative, project.forbidden)
    if forbidden:
        return Decision(False, f"No role may write {forbidden} (harness, settings or rules).")
    owner_only = matches(relative, project.owner_only)
    if owner_only:
        return Decision(False, f"{owner_only} is owner-only work; {role} may not write it.")
    if matches(relative, project.role_writes[role]) is None:
        areas = ", ".join(project.role_writes[role]) or "nothing tracked"
        return Decision(False, f"{role} may write only: {areas}. Blocked: {relative}")
    return ALLOW


def _check_command(role: str, command: str, project: Project) -> Decision:
    """Best-effort shell check; when in doubt it blocks (AC29).

    Each segment (split on ;, &&, ||, |, & and newlines) is checked from the folder the earlier
    `cd`s lead to:
    - interpreters with inline code (python -c, bash -c, node -e...) are blocked if the code
      names a protected path at all;
    - command substitution, $(...) or backticks, is always blocked;
    - read-only commands (cat, grep, ls...) and the harness's own commands may name
      protected paths, but may not redirect output into them;
    - any other command is blocked if any of its words points into a protected path.
    """
    if role not in project.role_writes:
        return Decision(False, f"Unknown role '{role}': commands are blocked.")
    if SUBSTITUTION.search(command):
        return Decision(False, "Command substitution ($(...) or backticks) is blocked.")
    cwd = project.root
    for segment in SEGMENT.split(command):
        try:
            words = shlex.split(segment)
        except ValueError:
            return Decision(False, "Cannot parse the command; blocked to be safe.")
        if not words:
            continue
        if words[0] == "cd" and len(words) > 1:
            cwd = (cwd / words[1]).resolve()
            continue
        if _merges_or_approves(words):
            return Decision(False, "Only the owner approves or merges; no role may do it.")
        hit = _protected_word(words, segment, cwd, project)
        if hit:
            return Decision(False, f"Command may write a protected path: {hit}")
    return ALLOW


def _merges_or_approves(words: list[str]) -> bool:
    program = Path(words[0]).name
    if program == "gh" and words[1:3] == ["pr", "merge"]:
        return True
    if program == "gh" and words[1:3] == ["pr", "review"]:
        return any(word in ("--approve", "-a") for word in words[3:])
    if program == "gh" and words[1:2] == ["api"]:
        joined = " ".join(words[2:])
        return bool(API_MERGE.search(joined) or API_APPROVE.search(joined))
    if program == "git" and words[1:2] == ["push"]:
        return any(_targets_default_branch(word) for word in words[2:])
    return False


def _targets_default_branch(refspec: str) -> bool:
    target = refspec.rsplit(":", 1)[-1].removeprefix("+").removeprefix("refs/heads/")
    return target in DEFAULT_BRANCHES


def _protected_word(words: list[str], segment: str, cwd: Path, project: Project) -> str | None:
    for target in REDIRECT.findall(segment):
        if _is_protected(target.strip("'\""), cwd, project):
            return target
    program = Path(words[0]).name
    if program in INTERPRETERS and any(flag in words for flag in ("-c", "-e")):
        script = " ".join(words[1:])
        return next((name for name in _protected_names(project) if _mentions(script, name)), None)
    if program in READ_ONLY or _is_harness_command(words):
        return None
    return next((word for word in words[1:] if _is_protected(word, cwd, project)), None)


def _is_protected(word: str, cwd: Path, project: Project) -> bool:
    relative = _relative(Path(word) if word.startswith("/") else cwd / word, project.root)
    return relative is not None and matches(relative, project.forbidden) is not None


def _protected_names(project: Project) -> list[str]:
    """Literal stems of the forbidden patterns: 'harness/' -> 'harness', '.env*' -> '.env'."""
    return [pattern.split("*")[0].rstrip("/") for pattern in project.forbidden]


def _mentions(script: str, name: str) -> bool:
    return re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w-])", script) is not None


def _is_harness_command(words: list[str]) -> bool:
    """`uv run harness-ledger ...` and friends: agents call these; they check their own input."""
    return words[0] == "uv" and any(word.startswith("harness-") for word in words)


def _relative(target: Path, root: Path) -> str | None:
    resolved = (root / target).resolve() if not target.is_absolute() else target.resolve()
    try:
        return resolved.relative_to(root.resolve()).as_posix()
    except ValueError:
        return None


def _inside(target: Path, folder: Path) -> bool:
    try:
        target.resolve().relative_to(folder.resolve())
    except ValueError:
        return False
    return True
