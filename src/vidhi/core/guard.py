"""Decides whether a role may make a tool call. The owner's own session is never limited."""

import os
import re
import shlex
import tempfile
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from vidhi.core.base_list import path_refusal, program_refusal
from vidhi.core.commands import owner_command_pattern
from vidhi.core.constants import (
    HALTED_LABEL,
    PIPELINE_LABEL,
    QUEUED_LABEL,
    READY_TO_MERGE_LABEL,
    RUNNING_LABEL,
)
from vidhi.core.heredoc import HEREDOC, NO_END, split_heredocs
from vidhi.core.interview_guard import interview_refusal
from vidhi.core.paths import matches
from vidhi.core.pipeline import READY
from vidhi.core.project import Project
from vidhi.core.shell_forms import SHELLS, inline_code, interpreter, reads_stdin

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
# An agent that could change or drop this variable could leave its role, and with it the guard.
ROLE_VARIABLE = "HARNESS_ROLE"
# Ways to set, unset or clear it, matched after quotes and backslashes are removed (so
# HARNESS_ROL''E and HARNESS_ROL\E count): an assignment, `unset`, `env -u`, and `env -i`, which
# starts from an empty environment. Merely naming it (grep, echo $HARNESS_ROLE) is fine.
ROLE_CHANGE = re.compile(
    r"\bHARNESS_ROLE\s*=|\bunset\b[^;&|]*\bHARNESS_ROLE\b|(?:-u|--unset)[=\s]*HARNESS_ROLE\b"
    r"|\benv\b(?:\s+-[^\s]*)*\s+(?:-i|--ignore-environment|-)(?:\s|$)"
)
# Owner commands, every one in vidhi.core.commands, plus any /allow-... No role may post one,
# anywhere in a command, because in an approver's own session Claude posts under the approver's
# login (vidhi.core.owner).
OWNER_COMMAND = owner_command_pattern()
OWNER_COMMAND_REASON = (
    "No role may post an owner command such as /approve-spec, valid R3 or block R3: they are the "
    "approvers' alone. Name it without the slash or the id instead."
)
# The variables that keep a team run away from the person's stored GitHub sign-in (see
# vidhi.adapters.claude_cli.minimal_env), and the git settings that name a credential helper or an
# SSH command. Setting, unsetting or clearing any of them, matched after quotes and backslashes are
# removed like ROLE_CHANGE, could point gh or git back at the owner's sign-in. Reading them is fine.
SIGN_IN_NAMES = (
    r"(?:GH_CONFIG_DIR|GH_TOKEN|GITHUB_TOKEN|GH_ENTERPRISE_TOKEN|GITHUB_ENTERPRISE_TOKEN"
    r"|GIT_CONFIG\w*|GIT_SSH|GIT_SSH_COMMAND)"
)
SIGN_IN_CHANGE = re.compile(
    rf"\b{SIGN_IN_NAMES}\s*\+?="
    rf"|\b(?:unset|export\s+-n)\b[^;&|]*\b{SIGN_IN_NAMES}\b"
    rf"|(?:-u|--unset)[=\s]*{SIGN_IN_NAMES}\b"
    # git setting names are case-insensitive; variable names are not.
    r"|(?i:\bcredential\.(?:\S*\.)?helper\b|\bcore\.sshCommand\b)"
)
# Command separators: && || ; | & and newlines, except the & and | inside >&, >| and &>.
SEGMENT = re.compile(r"&&|\|\||;|(?<![>&])\||(?<!>)&(?!>)|\n")
# The same, kept in the split result, so a segment knows whether a pipe feeds it.
SEPARATOR = re.compile(f"({SEGMENT.pattern})")
# Code the guard cannot read as text: encoded inline code, or code piped into a shell.
UNREADABLE_INLINE = (
    "This form of code cannot be checked (encoded, or piped into a shell or interpreter); "
    "write the command plainly."
)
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
# Marking a PR ready goes through the harness's own ready check, which refuses while a dispute is
# open: no role may run `gh pr ready`, the GraphQL mutation behind it, or add the ai:ready-to-merge
# label by hand.
READY_GATE = (
    "Mark a PR ready with `harness-ledger ready <pr>` (add --label for ai:ready-to-merge): it "
    "refuses while a dispute is open."
)
# The labels that start the pipeline or steer it: only people and the harness set them.
PIPELINE_LABELS = frozenset({READY, PIPELINE_LABEL, QUEUED_LABEL, RUNNING_LABEL, HALTED_LABEL})
PIPELINE_GATE = "The pipeline's labels are set by approvers and the harness; no role may add them."
# A label given to `gh api` as a field, such as -f labels[]=ready.
API_LABEL = re.compile(r"labels(?:\[\])?=(\S+)")
GRAPHQL_READY = re.compile(r"\bmarkPullRequestReadyForReview\b")
DEFAULT_BRANCHES = {"main", "master"}
# Redirects: >, >>, 2>, >&, >|, &>, &>>. The & and | inside them are not separators (SEGMENT).
REDIRECT = re.compile(r"(?:^|[^<0-9&>])(?:&>>?|\d*>>?[&|]?)\s*('[^']*'|\"[^\"]*\"|[^\s;&|]+)")


# Secret files, by file name, anywhere. A project adds its own in [paths] secrets. Matched without
# regard to case: Windows and macOS file systems ignore it.
SECRET_NAMES = (
    ".env",
    ".env.*",
    "*.env",
    ".envrc",
    "*.pem",
    "*.key",
    "id_rsa*",
    "id_ed25519*",
    "id_ecdsa*",
    "id_dsa*",
    ".git-credentials",
    ".netrc",
)
# Env templates hold no values; projects commit them for others to copy.
ENV_TEMPLATES = {".env.example", ".env.sample", ".env.template"}
# Secret folders: SSH keys, and the GitHub CLI's sign-in (Linux and macOS, then Windows).
SECRET_FOLDERS = (".ssh/", ".config/gh/", "github cli/")
# Sample names a glob is tried against, to tell whether it would pick a secret file.
SECRET_SAMPLES = (
    ".env",
    ".env.local",
    ".envrc",
    "server.pem",
    "server.key",
    "id_rsa",
    "id_ed25519",
)
# Ordinary names: a glob that also picks these is a broad search, not aimed at secrets, and falls
# under the known recursive-search gap (docs/system/technical-design.md).
ORDINARY_SAMPLES = ("app.py", "index.ts", "readme.md", "data.json")
# Secret names inside code (python -c, node -p, heredocs): checked as text. A dotted name such as
# server.key counts only after a quote, a slash or a space, so d.key in code does not.
SECRET_TEXT = re.compile(
    r"(?<![\w-])\.env(?!\.(?:example|sample|template)\b)(?![\w-])"
    r"|['\"/\s][\w.-]+\.(?:pem|key|env)\b"
    r"|\bid_(?:rsa|ed25519|ecdsa|dsa)\b|\.ssh\b|\.config/gh\b|\.git-credentials\b|\.netrc\b"
    r"|\.envrc\b",
    re.IGNORECASE,
)
# Programs that may name a secret file without opening it.
NAME_ONLY = {"ls", "echo", "printf", "test", "[", "stat", "basename", "dirname"}
# Searchers whose first plain argument is a pattern, not a file.
SEARCHERS = {"grep", "egrep", "fgrep", "rg"}
# Tools that read files, and the inputs that name what they read. Glob only lists names.
READ_TOOLS = {"Read": ("file_path",), "NotebookRead": ("notebook_path",), "Grep": ("path",)}
SECRET_REASON = "No role may read a secret file: {hit}"  # noqa: S105 (a message, not a password)


@dataclass(frozen=True)
class Decision:
    """The answer to one tool call. reason tells the agent which rule stopped it."""

    allowed: bool
    reason: str = ""


ALLOW = Decision(allowed=True)


def decide(
    role: str | None,
    tool_name: str,
    tool_input: dict[str, Any],
    project: Project,
    *,
    interview: bool = False,
) -> Decision:
    """Allow or block one tool call for a role. interview is true in a terminal interview, which
    has extra limits on how issues are created.
    """
    if role is None:
        return ALLOW
    extra = interview_refusal(tool_name, tool_input) if interview else None
    if extra:
        return Decision(False, extra)
    decision = _decide_by_rules(role, tool_name, tool_input, project)
    refusal = _base_list_refusal(tool_name, tool_input, project)
    if refusal is None:
        return decision
    if decision.allowed:
        return Decision(False, refusal)
    return Decision(False, f"{decision.reason} {refusal}")


def _decide_by_rules(
    role: str, tool_name: str, tool_input: dict[str, Any], project: Project
) -> Decision:
    """Apply the role's rules to one tool call. Secret files are checked first, so that even reading
    them is blocked.
    """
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


def _base_list_refusal(tool_name: str, tool_input: dict[str, Any], project: Project) -> str | None:
    """Why the base list refuses this call, or None. Checked before every other rule."""
    target = tool_input.get(FILE_WRITE_TOOLS.get(tool_name, ""))
    if isinstance(target, str) and target:
        relative = _relative(Path(target), project.root)
        return path_refusal(relative) if relative else None
    command = tool_input.get("command")
    if tool_name != "Bash" or not isinstance(command, str):
        return None
    split = split_heredocs(command)
    if split is None:
        return None  # the role's rules block a heredoc with no end
    for segment, _piped in _segments(split[0]):
        try:
            words = [word for word in shlex.split(segment) if word != HEREDOC]
        except ValueError:
            continue  # the command check below blocks what it cannot read
        refusal = program_refusal([*words[:1], *_unwrap(words)[:1]])
        if refusal:
            return refusal
    return None


def _check_write(role: str, target: Path, project: Project) -> Decision:
    """Allow a file write only in the role's own folders, or in the system temp folder."""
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


# Allowed to be long: one rule after another, so a reader can check them top to bottom. Splitting
# it up would hide the order.
def _check_command(role: str, command: str, project: Project) -> Decision:  # noqa: C901, PLR0912
    """Check a shell command and block it when in doubt. This is best effort: a script the agent
    wrote can still get past.
    """
    if role not in project.role_writes:
        return Decision(False, f"Unknown role '{role}': commands are blocked.")
    unquoted = re.sub(r"[\\'\"]", "", command)
    if ROLE_CHANGE.search(unquoted):
        return Decision(False, f"Commands may not touch {ROLE_VARIABLE}: the role is fixed.")
    if OWNER_COMMAND.search(command):
        return Decision(False, OWNER_COMMAND_REASON)
    if SUBSTITUTION.search(command):
        return Decision(False, "Command substitution ($(...) or backticks) is blocked.")
    if "<<" in command:
        found = _secret_text(command, project)
        if found:
            return Decision(False, SECRET_REASON.format(hit=found))
    split = split_heredocs(command)
    if split is None:
        return Decision(False, NO_END)
    command_lines, _heredoc_text = split
    cwd = project.root
    for segment, piped in _segments(command_lines):
        try:
            words = shlex.split(segment)
        except ValueError:
            return Decision(False, "Cannot parse the command; blocked to be safe.")
        fed = piped or HEREDOC in words
        words = [word for word in words if word != HEREDOC]
        if not words:
            continue
        if words[0] == "cd" and len(words) > 1:
            cwd = (cwd / words[1]).resolve()
            continue
        # Owner-only commands first, then secret files, then protected paths.
        gate = _segment_gate(words, fed)
        if gate:
            return Decision(False, gate)
        secret = _secret_word(words, segment, cwd, project)
        if secret:
            return Decision(False, SECRET_REASON.format(hit=secret))
        hit = _protected_word(words, segment, cwd, project)
        if hit:
            return Decision(False, f"Command may write a protected path: {hit}")
    # Checked last, so a command that also merges or writes a protected path gets that reason.
    if SIGN_IN_CHANGE.search(unquoted):
        return Decision(False, "Commands may not change how gh and git sign in to GitHub.")
    return ALLOW


def _segments(text: str) -> list[tuple[str, bool]]:
    """Split a command line into its parts, and say for each whether output is piped into it."""
    segments: list[tuple[str, bool]] = []
    piped = False
    last = ""
    for index, part in enumerate(SEPARATOR.split(text)):
        if index % 2:
            # The |& form splits into | and an empty part, so the pipe carries over.
            piped = part == "|" or (piped and not last.strip())
        else:
            segments.append((part, piped))
            last = part
    return segments


def _segment_gate(words: list[str], piped: bool) -> str | None:
    """Why one part of a command is blocked: owner only, or code the guard cannot see."""
    program = _unwrap(words)
    family = interpreter(program[0]) if program else None
    if family is not None and piped and reads_stdin(family, program):
        return UNREADABLE_INLINE
    # Any word after xargs counts, because xargs' own options (-a file, -n 1) come before it.
    xargs = next((i for i, word in enumerate(words) if Path(word).name == "xargs"), None)
    if xargs is not None and any(interpreter(word) for word in words[xargs + 1 :]):
        return UNREADABLE_INLINE
    return _owner_gate(words)


def _interpreter_start(words: list[str]) -> int | None:
    """Where a shell or a program such as python starts in the words, or None."""
    if not words or Path(words[0]).name in READ_ONLY | NAME_ONLY | SEARCHERS:
        return None
    return next((index for index, word in enumerate(words) if interpreter(word)), None)


def _runs_interpreter(words: list[str]) -> bool:
    """Whether the words run a shell or interpreter, after skipping wrappers such as env."""
    return _interpreter_start(_unwrap(words)) is not None


def _interpreter_gate(words: list[str]) -> str | None:
    """Why the code typed into a shell or a program such as python is blocked, or None."""
    start = _interpreter_start(words)
    if start is None:
        return None
    words = words[start:]
    family = interpreter(words[0]) or ""
    code, unreadable = inline_code(family, words)
    if unreadable:
        return UNREADABLE_INLINE
    if code is None:
        return None
    if INLINE_MERGE.search(" ".join(words[1:])):
        return OWNER_ONLY_GATE
    return _shell_gate(code) if family in SHELLS else None


def _owner_gate(words: list[str]) -> str | None:
    """Why the words merge, approve, use the token or run unreadable code, or None."""
    words = _unwrap(words)
    if not words:
        return None
    gate = _interpreter_gate(words)
    if gate:
        return gate
    program = Path(words[0]).name
    if program == "gh":
        return _gh_gate(_drop_flags(words[1:], GH_VALUE_FLAGS))
    if program == "git":
        rest = _drop_leading_flags(words[1:], GIT_VALUE_FLAGS)
        if rest[:1] == ["push"] and any(_targets_default_branch(word) for word in rest[1:]):
            return OWNER_ONLY_GATE
    return None


def _shell_gate(script: str) -> str | None:
    """A shell's inline code (`bash -lc '<script>'`, `cmd /c ...`): check each of its commands the
    same way as a command of its own, pipes included."""
    for segment, piped in _segments(script):
        try:
            inner = shlex.split(segment)
        except ValueError:
            return "Cannot parse the inline script; blocked to be safe."
        gate = _segment_gate(inner, piped) if inner else None
        if gate:
            return gate
    return None


def _gh_gate(rest: list[str]) -> str | None:
    """Why a GitHub command (gh) is for the owner only, or None."""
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
        if GRAPHQL_READY.search(joined):
            return READY_GATE
    if rest[:2] == ["pr", "ready"] and "--undo" not in rest:
        return READY_GATE
    if _adds_ready_label(rest):
        return READY_GATE
    if _adds_pipeline_label(rest):
        return PIPELINE_GATE
    return None


def _adds_pipeline_label(rest: list[str]) -> bool:
    """Whether a gh command adds a label that starts or steers the pipeline."""
    values: list[str] = []
    for index, word in enumerate(rest):
        if word in ("--add-label", "--label", "-l"):
            values += rest[index + 1 : index + 2]
        elif word.startswith(("--add-label=", "--label=")):
            values.append(word.split("=", 1)[1])
        elif rest[:1] == ["api"]:
            values += API_LABEL.findall(word)
    return any(name.strip() in PIPELINE_LABELS for value in values for name in value.split(","))


def _adds_ready_label(rest: list[str]) -> bool:
    """Whether a gh command adds the ready-to-merge label."""
    named = [index for index, word in enumerate(rest) if READY_TO_MERGE_LABEL in word]
    if not named:
        return False
    if rest[:1] == ["api"]:
        joined = " ".join(rest)
        return re.search(r"(?:-X|--method)[=\s]*DELETE\b", joined) is None
    return any(
        not (index > 0 and rest[index - 1] == "--remove-label")
        and not rest[index].startswith("--remove-label=")
        for index in named
    )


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
    """The secret a read tool would open: a path it names, or a Grep glob that would pick one."""
    for key in READ_TOOLS.get(tool_name, ()):
        value = tool_input.get(key)
        if isinstance(value, str) and value and _is_secret(value, project.root, project):
            return value
    pattern = tool_input.get("glob") if tool_name == "Grep" else None
    if isinstance(pattern, str) and _glob_picks_secret(pattern):
        return pattern
    return None


def _secret_word(words: list[str], segment: str, cwd: Path, project: Project) -> str | None:
    """The secret file a word of a command names, or None."""
    if _runs_interpreter(words):
        return _secret_text(segment, project)
    words = _unwrap(words)
    if not words or Path(words[0]).name in NAME_ONLY:
        return None
    for word in _file_arguments(words):
        candidate = word.lstrip("<@").split("=", 1)[-1]
        if not candidate:
            continue
        if any(char in candidate for char in "*?["):
            if _glob_picks_secret(candidate):
                return word
        elif _is_secret(candidate, cwd, project):
            return word
    return None


def _file_arguments(words: list[str]) -> list[str]:
    """The words that may be files. For grep and rg the first plain argument is the pattern
    (unless -e gives it); -f names a pattern file, which is read, so it stays."""
    if Path(words[0]).name not in SEARCHERS:
        return words[1:]
    files: list[str] = []
    pattern_given = False
    skip_next = False
    for index, word in enumerate(words[1:], start=1):
        if skip_next:
            skip_next = False
        elif word in ("-e", "--regexp"):
            pattern_given = True
            skip_next = True
        elif word.startswith("-"):
            if word in ("-f", "--file") and index + 1 < len(words):
                files.append(words[index + 1])
                skip_next = True
        elif not pattern_given:
            pattern_given = True
        else:
            files.append(word)
    return files


def _secret_text(text: str, project: Project) -> str | None:
    """The first secret file name found in a piece of code, or None."""
    found = SECRET_TEXT.search(text)
    if found:
        return found.group(0).strip("'\" /")
    return next((name for name in project.secrets if name in text), None)


def _is_secret(text: str, cwd: Path, project: Project) -> bool:
    """Whether a path names a secret file. Upper and lower case count as the same, and env example
    files are allowed.
    """
    text = text.replace("\\", "/")
    path = Path(os.path.expanduser(text))
    if not path.is_absolute():
        path = cwd / path
    name = path.name.lower()
    if name in ENV_TEMPLATES:
        return False
    if any(fnmatchcase(name, pattern) for pattern in SECRET_NAMES):
        return True
    posix = path.as_posix().lower() + ("/" if text.endswith("/") else "")
    if any(
        f"/{folder}" in posix or posix.endswith(f"/{folder.rstrip('/')}")
        for folder in SECRET_FOLDERS
    ):
        return True
    relative = _relative(path, project.root)
    secrets = tuple(secret.lower() for secret in project.secrets)
    return relative is not None and matches(relative.lower(), secrets) is not None


def _glob_picks_secret(pattern: str) -> bool:
    """Whether a search pattern aimed at secrets, such as *.pem, would find one."""
    lowered = pattern.replace("\\", "/").lower()
    if any(folder.rstrip("/") in lowered for folder in SECRET_FOLDERS):
        return True
    last = lowered.rsplit("/", 1)[-1]
    if any(fnmatchcase(sample, last) for sample in ORDINARY_SAMPLES):
        return False
    return any(
        fnmatchcase(sample, last) and (last.startswith(".") or not sample.startswith("."))
        for sample in SECRET_SAMPLES
    )


def _targets_default_branch(refspec: str) -> bool:
    """Whether a git push would write to main or master."""
    target = refspec.rsplit(":", 1)[-1].removeprefix("+").removeprefix("refs/heads/")
    return target in DEFAULT_BRANCHES


def _protected_word(words: list[str], segment: str, cwd: Path, project: Project) -> str | None:
    """The first word of a command that could write to a protected path, or None."""
    for target in REDIRECT.findall(segment):
        if _is_protected(target.strip("'\""), cwd, project):
            return target
    if _is_harness_command(words):
        return None
    if _runs_interpreter(words):
        return next((name for name in _protected_names(project) if _mentions(segment, name)), None)
    if Path(words[0]).name in READ_ONLY:
        return None
    return next((word for word in words[1:] if _is_protected(word, cwd, project)), None)


def _is_protected(word: str, cwd: Path, project: Project) -> bool:
    """Whether a word, taken as a path from cwd, falls in the forbidden list (floor included)."""
    relative = _relative(Path(word) if word.startswith("/") else cwd / word, project.root)
    return relative is not None and matches(relative, project.forbidden) is not None


def _protected_names(project: Project) -> list[str]:
    """Literal stems of the forbidden patterns: 'harness/' -> 'harness', '.env*' -> '.env'."""
    return [pattern.split("*")[0].rstrip("/") for pattern in project.forbidden]


def _mentions(script: str, name: str) -> bool:
    """Whether code mentions a protected name as a whole word."""
    return re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w-])", script) is not None


def _is_harness_command(words: list[str]) -> bool:
    """Whether the program being run is one of the harness's own commands."""
    program = _program_after(words, {"uv": ("run",), "uvx": ()})
    return program is not None and program.startswith("harness-")


def _program_after(words: list[str], launchers: dict[str, tuple[str, ...]]) -> str | None:
    """The program a launcher runs: `uv run [--flags] <program>`, `uvx --from X <program>`."""
    name = Path(words[0]).name
    if name not in launchers:
        return name
    rest = words[1:]
    subcommand = launchers[name]
    if subcommand:
        if rest[:1] != list(subcommand):
            return None
        rest = rest[1:]
    index = 0
    while index < len(rest) and rest[index].startswith("-"):
        has_value = "=" not in rest[index] and rest[index] in {
            "--from",
            "--with",
            "--project",
            "-p",
        }
        index += 2 if has_value else 1
    return rest[index] if index < len(rest) else None


def _relative(target: Path, root: Path) -> str | None:
    """The path inside the repository, or None if it points outside. Links and .. are followed
    first.
    """
    resolved = (root / target).resolve() if not target.is_absolute() else target.resolve()
    try:
        return resolved.relative_to(root.resolve()).as_posix()
    except ValueError:
        return None


def _inside(target: Path, folder: Path) -> bool:
    """Whether target is inside folder, after resolving both (used for the temp folder)."""
    try:
        target.resolve().relative_to(folder.resolve())
    except ValueError:
        return False
    return True
