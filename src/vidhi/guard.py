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
7. No role reads, prints or copies a secret file (spec 001 AC25, ADR 0001 section 3): the read
   tools and every shell command are checked, read-only commands included. This check runs
   before rule 2, so reading tools are not always allowed for a role.
"""

import os
import re
import shlex
import tempfile
from dataclasses import dataclass
from fnmatch import fnmatchcase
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
# GraphQL mutations that merge, or turn on auto-merge.
GRAPHQL_MERGE = re.compile(r"\b(mergePullRequest|enablePullRequestAutoMerge)\b")
# Any of these anywhere in inline code (python -c, node -e...) counts as a merge or approve.
INLINE_MERGE = re.compile(
    r"\bpr\s+merge\b|--approve\b|pulls/\d+/merge\b|event=APPROVE\b"
    r"|\bmergePullRequest\b|\benablePullRequestAutoMerge\b|\bauth\s+token\b",
    re.IGNORECASE,
)
# Wrappers that run the command after them: `env gh ...`, `command gh ...`.
WRAPPERS = {"env", "command", "exec", "nohup", "time", "xargs", "sudo"}
WRAPPER_VALUE_FLAGS = {"-u", "--unset", "-C", "--chdir"}
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# Global options that take a value and may come before the subcommand.
GH_VALUE_FLAGS = {"-R", "--repo"}
GIT_VALUE_FLAGS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
OWNER_ONLY_GATE = "Only the owner approves or merges; no role may do it."
DEFAULT_BRANCHES = {"main", "master"}
# Redirects: >, >>, 2>, >&, >|, &>, &>>. The & and | inside them are not separators (SEGMENT).
REDIRECT = re.compile(r"(?:^|[^<0-9&>])(?:&>>?|\d*>>?[&|]?)\s*('[^']*'|\"[^\"]*\"|[^\s;&|]+)")


# Secret files, by file name, anywhere (spec 001 AC25). A project adds its own in [paths] secrets.
SECRET_NAMES = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "id_rsa*",
    "id_ed25519*",
    "id_ecdsa*",
    "id_dsa*",
)
# Env templates hold no values; projects commit them for others to copy.
ENV_TEMPLATES = {".env.example", ".env.sample", ".env.template"}
# Secret folders: SSH keys, and the GitHub CLI's sign-in (Linux and macOS, then Windows).
SECRET_FOLDERS = (".ssh/", ".config/gh/", "GitHub CLI/")
# Sample names a glob pattern is tried against, to tell whether it would pick a secret file.
SECRET_SAMPLES = (".env", ".env.local", "server.pem", "server.key", "id_rsa", "id_ed25519")
# Secret names inside inline code (python -c, bash -c): checked as text.
SECRET_TEXT = re.compile(
    r"(?<![\w-])\.env(?!\.(?:example|sample|template)\b)(?![\w-])|\.pem\b|\.key\b"
    r"|\bid_(?:rsa|ed25519|ecdsa|dsa)\b|\.ssh\b|\.config/gh\b"
)
# Tools that read files, and the input that names what they read.
READ_TOOLS = {"Read": ("file_path",), "NotebookRead": ("notebook_path",), "Grep": ("path",)}
GLOB_INPUTS = {"Grep": "glob", "Glob": "pattern"}
SECRET_REASON = "No role may read a secret file: {hit}"  # noqa: S105 (a message, not a password)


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
    hit = _secret_tool_input(tool_name, tool_input, project)
    if hit:
        return Decision(False, SECRET_REASON.format(hit=hit))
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
        gate = _owner_gate(words)
        if gate:
            return Decision(False, gate)
        secret = _secret_word(words, cwd, project)
        if secret:
            return Decision(False, SECRET_REASON.format(hit=secret))
        hit = _protected_word(words, segment, cwd, project)
        if hit:
            return Decision(False, f"Command may write a protected path: {hit}")
    return ALLOW


def _owner_gate(words: list[str]) -> str | None:
    """Why the words approve, merge or touch the token; None when they do not (spec 002 AC24).

    Wrappers (env, command, VAR=x) are skipped and global flags (gh -R, git -C) are dropped
    wherever they stand. Inline code (bash -c, python -c) is checked as text.
    """
    words = _unwrap(words)
    if not words:
        return None
    program = Path(words[0]).name
    if program in INTERPRETERS and any(flag in words for flag in ("-c", "-e")):
        script = " ".join(words[1:])
        if INLINE_MERGE.search(script):
            return OWNER_ONLY_GATE
        if program in {"bash", "sh", "zsh"}:
            return _shell_gate(words)
        return None
    if program == "gh":
        return _gh_gate(_drop_flags(words[1:], GH_VALUE_FLAGS))
    if program == "git":
        rest = _drop_leading_flags(words[1:], GIT_VALUE_FLAGS)
        if rest[:1] == ["push"] and any(_targets_default_branch(word) for word in rest[1:]):
            return OWNER_ONLY_GATE
    return None


def _shell_gate(words: list[str]) -> str | None:
    """`bash -c '<script>'`: check each command of the script the same way."""
    flag = words.index("-c") if "-c" in words else words.index("-e")
    for segment in SEGMENT.split(" ".join(words[flag + 1 :])):
        try:
            inner = shlex.split(segment)
        except ValueError:
            return "Cannot parse the inline script; blocked to be safe."
        gate = _owner_gate(inner) if inner else None
        if gate:
            return gate
    return None


def _gh_gate(rest: list[str]) -> str | None:
    if rest[:1] == ["auth"]:
        return "gh auth is the owner's: it can show or change the token. No role may run it."
    if rest[:2] == ["pr", "merge"]:
        return OWNER_ONLY_GATE
    if rest[:2] == ["pr", "review"] and any(_is_approve_flag(word) for word in rest[2:]):
        return OWNER_ONLY_GATE
    if rest[:1] == ["api"]:
        joined = " ".join(rest[1:])
        if API_MERGE.search(joined) or API_APPROVE.search(joined) or GRAPHQL_MERGE.search(joined):
            return OWNER_ONLY_GATE
    return None


def _is_approve_flag(word: str) -> bool:
    """--approve, --approve=true, -a, or a short-flag cluster with a in it (-ab)."""
    if word.startswith("--"):
        return word == "--approve" or word.startswith("--approve=")
    return word.startswith("-") and "a" in word[1:]


def _unwrap(words: list[str]) -> list[str]:
    """Skip `env`, `command`, `VAR=x` and their options to reach the real program."""
    index = 0
    wrapped = False
    while index < len(words):
        word = words[index]
        if Path(word).name in WRAPPERS:
            wrapped = True
        elif not (ASSIGNMENT.match(word) or (wrapped and word.startswith("-"))):
            break
        index += 2 if wrapped and word in WRAPPER_VALUE_FLAGS else 1
    return words[index:]


def _drop_flags(words: list[str], value_flags: set[str]) -> list[str]:
    """Remove value flags (`-R x`, `--repo=x`) anywhere in the words."""
    kept: list[str] = []
    skip = False
    for word in words:
        if skip:
            skip = False
        elif word in value_flags:
            skip = True
        elif any(word.startswith(f"{flag}=") for flag in value_flags if flag.startswith("--")):
            continue
        else:
            kept.append(word)
    return kept


def _drop_leading_flags(words: list[str], value_flags: set[str]) -> list[str]:
    """Remove the global options before git's subcommand (`git -C . push`)."""
    index = 0
    while index < len(words) and words[index].startswith("-"):
        index += 2 if words[index] in value_flags else 1
    return words[index:]


def _secret_tool_input(tool_name: str, tool_input: dict[str, Any], project: Project) -> str | None:
    """The secret a read tool would open: a path it names, or a glob that would pick one."""
    for key in READ_TOOLS.get(tool_name, ()):
        value = tool_input.get(key)
        if isinstance(value, str) and value and _is_secret(value, project.root, project):
            return value
    key = GLOB_INPUTS.get(tool_name)
    pattern = tool_input.get(key) if key else None
    if isinstance(pattern, str) and _glob_picks_secret(pattern, project):
        return pattern
    return None


def _secret_word(words: list[str], cwd: Path, project: Project) -> str | None:
    """A shell word naming a secret file: `.env`, `<.env`, `@.env`, `--file=.env`, `~/.ssh/x`."""
    program = Path(words[0]).name
    if program in INTERPRETERS and any(flag in words for flag in ("-c", "-e")):
        script = " ".join(words[1:])
        found = SECRET_TEXT.search(script)
        if found:
            return found.group(0)
        return next((name for name in project.secrets if name in script), None)
    for word in words[1:]:
        candidate = word.lstrip("<@").split("=", 1)[-1]
        if candidate and _is_secret(candidate, cwd, project):
            return word
    return None


def _is_secret(text: str, cwd: Path, project: Project) -> bool:
    path = Path(os.path.expanduser(text))
    if not path.is_absolute():
        path = cwd / path
    name = path.name
    if name in ENV_TEMPLATES:
        return False
    if any(fnmatchcase(name, pattern) for pattern in SECRET_NAMES):
        return True
    posix = path.as_posix() + ("/" if text.endswith("/") else "")
    if any(
        f"/{folder}" in posix or posix.endswith(f"/{folder.rstrip('/')}")
        for folder in SECRET_FOLDERS
    ):
        return True
    relative = _relative(path, project.root)
    return relative is not None and matches(relative, project.secrets) is not None


def _glob_picks_secret(pattern: str, project: Project) -> bool:
    """Whether a glob such as `**/.env*` or `*.pem` would pick a secret file."""
    if any(folder.rstrip("/") in pattern for folder in SECRET_FOLDERS):
        return True
    last = pattern.rsplit("/", 1)[-1]
    samples = SECRET_SAMPLES + tuple(Path(secret).name for secret in project.secrets)
    return any(fnmatchcase(sample, last) for sample in samples) and last not in {"*", "**"}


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
