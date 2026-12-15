"""What harness-init finds in a repository and the files it would write (spec 003 AC7 to AC10).

Why a module of its own: everything here is a plain function of a folder and the owner's answers,
with no questions and no GitHub, so the rules about defaults, merging and never overwriting can be
tested without a terminal. vidhi.services.setup holds the conversation around it.
"""

import json
import re
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, cast

from vidhi.release import STAMPS, restamp

CLAUDE_SETTINGS = ".claude/settings.json"
PROJECT_SETTINGS = ".harness/project.toml"
TEMPLATE_PREFIX = "project-template/"
MARKETPLACES = "extraKnownMarketplaces"
PLUGINS = "enabledPlugins"
PLUGIN_ID = "vidhi@vidhi"

# Folders never searched for stacks or tests: tools' own folders, which can be huge and say
# nothing about the project.
SKIP = frozenset({"node_modules", "venv", "env", "__pycache__", "dist", "build", "target"})
TEST_FOLDER_NAMES = ("tests", "test", "__tests__")
PYTHON_MARKERS = ("pyproject.toml", "setup.py", "setup.cfg", "Pipfile")
# The forms a GitHub remote takes: https://github.com/o/r(.git), git@github.com:o/r(.git) and
# ssh://git@github.com/o/r(.git). Groups 1 and 2 are the owner and the repository's name.
GITHUB_REMOTE = re.compile(r"github\.com[:/]([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


class SetupError(Exception):
    """The setup cannot go ahead; the message says why and what to do."""


@dataclass(frozen=True)
class Found:
    """What the command found in the repository, offered as defaults (AC8).

    empty means the repository holds nothing but .git: a new project, with nothing to suggest.
    sources are folders that hold code, used for the engineer's write areas.
    """

    repository: str
    stack: tuple[str, ...]
    tests: tuple[str, ...]
    protected: tuple[str, ...]
    approvers: tuple[str, ...]
    sources: tuple[str, ...]
    empty: bool


@dataclass(frozen=True)
class Answers:
    """The owner's answers that go into the files."""

    repository: str
    project_id: str
    stack: tuple[str, ...]
    tests: tuple[str, ...]
    protected: tuple[str, ...]
    sources: tuple[str, ...]


@dataclass(frozen=True)
class FileChange:
    """One template file and what happens to it in the project.

    action is "add" (a new file), "merge" (an existing file with the harness's entries inserted)
    or "keep" (exists and stays as it is). content is the whole new text for add and merge; note
    says why a file is kept or what a merge left alone.
    """

    path: str
    action: str
    content: str
    note: str = ""


def git_toplevel(folder: Path) -> Path | None:
    """The top folder of the git repository folder is in, or None outside one (AC12, check C5).

    git prints forward slashes on Windows too (C:/Users/...), which Path reads correctly.
    """
    try:
        # Fixed git command; the folder is passed as one argument, never through a shell.
        result = subprocess.run(  # noqa: S603
            ["git", "-C", str(folder), "rev-parse", "--show-toplevel"],  # noqa: S607
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(result.stdout.strip())


def remote_repository(root: Path) -> str:
    """owner/name of the origin remote when it is on GitHub, else "" (the command then asks)."""
    try:
        # Fixed git command; the folder is passed as one argument, never through a shell.
        result = subprocess.run(  # noqa: S603
            ["git", "-C", str(root), "remote", "get-url", "origin"],  # noqa: S607
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return ""
    found = GITHUB_REMOTE.search(result.stdout.strip())
    return f"{found.group(1)}/{found.group(2)}" if found else ""


def find_defaults(root: Path) -> Found:
    """Look at the repository and work out the defaults to offer (AC8).

    How:
    1. a repository with nothing but .git is new and empty: only the remote is read, nothing else
       is suggested, because there is nothing to base a suggestion on;
    2. the stack comes from marker files in the top folder and in each folder one level down
       (see _stacks_in);
    3. code folders are the folders one level down that hold a marker, and src/ when it exists;
    4. test folders are folders named tests, test or __tests__ up to two levels down;
    5. docs/adr/ is offered as protected when it exists, as the template protects it;
    6. the remote's owner is offered as the approver.
    """
    repository = remote_repository(root)
    if not any(path.name != ".git" for path in root.iterdir()):
        return Found(repository, (), (), (), (), (), empty=True)
    stacks = set(_stacks_in(root))
    sources: list[str] = []
    for child in _folders(root):
        found = _stacks_in(child)
        stacks |= set(found)
        if found or _has_marker(child):
            sources.append(f"{child.name}/")
    if (root / "src").is_dir() and "src/" not in sources:
        sources.insert(0, "src/")
    tests = [
        f"{path.relative_to(root).as_posix()}/"
        for level in (_folders(root), [g for c in _folders(root) for g in _folders(c)])
        for path in level
        if path.name in TEST_FOLDER_NAMES
    ]
    protected = ("docs/adr/",) if (root / "docs" / "adr").is_dir() else ()
    approvers = (repository.split("/")[0],) if repository else ()
    return Found(
        repository,
        tuple(sorted(stacks)),
        tuple(tests),
        protected,
        approvers,
        tuple(sources),
        empty=False,
    )


def _folders(folder: Path) -> list[Path]:
    """The folders directly in folder, sorted, without hidden ones and tools' folders."""
    return sorted(
        path
        for path in folder.iterdir()
        if path.is_dir() and not path.name.startswith(".") and path.name not in SKIP
    )


def _has_marker(folder: Path) -> bool:
    """Whether folder holds a file that marks a code project of any stack the harness knows."""
    return (folder / "package.json").is_file() or any(
        (folder / name).is_file() for name in PYTHON_MARKERS
    )


def _stacks_in(folder: Path) -> list[str]:
    """The stacks whose markers are directly in folder.

    python: pyproject.toml, setup.py, setup.cfg, Pipfile or a requirements*.txt.
    typescript-react: a package.json that depends on react, with typescript among its
    dependencies or a tsconfig.json beside it. A package.json that is not valid JSON is skipped:
    a suggestion is only a default, so a wrong guess costs one answer, not a failure.
    """
    stacks: list[str] = []
    if any((folder / name).is_file() for name in PYTHON_MARKERS) or any(
        folder.glob("requirements*.txt")
    ):
        stacks.append("python")
    package = folder / "package.json"
    if package.is_file():
        try:
            data: Any = json.loads(package.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        names: set[str] = set()
        if isinstance(data, dict):
            manifest = cast(dict[str, object], data)
            for key in ("dependencies", "devDependencies"):
                section = manifest.get(key)
                if isinstance(section, dict):
                    names |= {str(name) for name in cast(dict[str, object], section)}
        typescript = "typescript" in names or (folder / "tsconfig.json").is_file()
        if "react" in names and typescript:
            stacks.append("typescript-react")
    return stacks


def available_stacks(rules_dir: Path, root: Path) -> tuple[str, ...]:
    """Every stack a project can name: the generic stack rules and the project's own.

    An answer outside this list is refused, so the written settings always resolve and pass the
    health check (AC11). .extra.md files extend a rule and are not stacks of their own.
    """
    names: set[str] = set()
    for folder in (rules_dir / "stack", root / ".harness" / "rules" / "stack"):
        if folder.is_dir():
            names |= {p.stem for p in folder.glob("*.md") if not p.name.endswith(".extra.md")}
    return tuple(sorted(names))


def template_dir() -> Path | None:
    """Where the project template is: bundled in the wheel as vidhi/_template (what uvx runs,
    see pyproject.toml), or the repository's project-template/ in a development checkout. None if
    neither exists; the command then says the package is broken."""
    # This module sits one folder below the package root (vidhi/<layer>/), so go up twice.
    package = Path(__file__).resolve().parents[1]
    for folder in (package / "_template", package.parents[1] / "project-template"):
        if folder.is_dir():
            return folder
    return None


def plan_files(root: Path, template: Path, answers: Answers, version: str) -> list[FileChange]:
    """One FileChange per template file, in path order, without writing anything (AC9, AC10).

    How:
    1. read each template file and write the running version into its version stamps, so every
       place names the version of the command that runs (AC7, check C1);
    2. fill the project settings from the answers;
    3. a file that does not exist is added; .claude/settings.json that exists is merged
       (merge_settings), or kept when it already has the harness's entries; any other file that
       exists is owned whole by the harness and is kept, never overwritten.
    """
    changes: list[FileChange] = []
    for path in sorted(p for p in template.rglob("*") if p.is_file()):
        relative = path.relative_to(template).as_posix()
        content = stamp(relative, path.read_text(encoding="utf-8"), version)
        if relative == PROJECT_SETTINGS:
            content = fill_project_settings(content, answers)
        target = root / relative
        if not target.exists():
            changes.append(FileChange(relative, "add", content))
        elif relative == CLAUDE_SETTINGS:
            # Bytes, decoded by hand, so a CRLF file keeps its \r\n (read_text would drop them).
            existing = target.read_bytes().decode("utf-8")
            merged, notes = merge_settings(existing, version)
            if merged == existing:
                note = "; ".join(notes) or "already has the harness's entries"
                changes.append(FileChange(relative, "keep", existing, note))
            else:
                changes.append(FileChange(relative, "merge", merged, "; ".join(notes)))
        else:
            changes.append(FileChange(relative, "keep", "", "exists; left as it is"))
    return changes


def stamp(relative: str, text: str, version: str) -> str:
    """text of the template file at relative, with the running version in every version stamp.

    Uses the release's own stamp patterns for project-template/ (vidhi.release.STAMPS), so the
    places the command fills are exactly the places a release bumps. PurePosixPath.match compares
    from the right, so ".github/workflows/*.yml" matches that file wherever the template sits.
    """
    for entry in STAMPS:
        if entry.glob.startswith(TEMPLATE_PREFIX) and PurePosixPath(relative).match(
            entry.glob.removeprefix(TEMPLATE_PREFIX)
        ):
            text = restamp(text, entry.pattern, version)
    return text


def _toml_list(items: tuple[str, ...]) -> str:
    """A TOML list of strings. json.dumps gives a valid TOML basic string for any text."""
    return "[" + ", ".join(json.dumps(item) for item in items) + "]"


def engineer_writes(answers: Answers) -> tuple[str, ...]:
    """The engineer's write areas: the code folders (src/ when none was found), the test folders,
    and the plans and system docs it keeps current. Repeats are dropped, order kept."""
    areas = [*(answers.sources or ("src/",)), *answers.tests, "docs/plans/", "docs/system/"]
    return tuple(dict.fromkeys(areas))


def fill_project_settings(template: str, answers: Answers) -> str:
    """The template's project.toml with the answers in place, its comments kept.

    How: each setting is one line in the template, replaced whole by a pattern anchored at the
    start of the line. The engineer's write line is the first `write =` after [roles.engineer].
    The result is parsed again, so a template change that breaks a pattern stops the command
    instead of writing a wrong file.
    """
    replacements = (
        (r'^id = ".*"$', f"id = {json.dumps(answers.project_id)}"),
        (r'^repository = ".*"$', f"repository = {json.dumps(answers.repository)}"),
        (r"^forbidden = \[.*\]$", f"forbidden = {_toml_list(answers.protected)}"),
        (r"^tests = \[.*\]$", f"tests = {_toml_list(answers.tests)}"),
        (r"^stack = \[.*\]$", f"stack = {_toml_list(answers.stack)}"),
        (
            r"(^\[roles\.engineer\]\n(?:.*\n)*?)write = \[.*\]$",
            rf"\g<1>write = {_toml_list(engineer_writes(answers))}",
        ),
    )
    text = template
    for pattern, replacement in replacements:
        # A function as the replacement, so a backslash in an answer is never read as a group.
        text, count = re.subn(
            pattern, lambda m, r=replacement: m.expand(r), text, count=1, flags=re.MULTILINE
        )
        if count != 1:
            raise SetupError(f"The template's {PROJECT_SETTINGS} has no line for {pattern!r}.")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise SetupError(f"The filled {PROJECT_SETTINGS} is not valid TOML: {error}") from error
    if data["project"]["repository"] != answers.repository:
        raise SetupError(f"The filled {PROJECT_SETTINGS} lost the repository.")
    return text


def write_files(root: Path, changes: list[FileChange]) -> list[str]:
    """Write every added or merged file under root; return their paths.

    newline="" writes the text exactly as planned: template files have LF (CLAUDE.md rule 7), a
    merged file keeps its own line endings.
    """
    written: list[str] = []
    for change in changes:
        if change.action in ("add", "merge"):
            target = root / change.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(change.content, encoding="utf-8", newline="")
            written.append(change.path)
    return written


# Merging .claude/settings.json ------------------------------------------------------------------


def vidhi_marketplace(version: str) -> dict[str, Any]:
    """The marketplace entry the harness needs: vidhi from this repository at v<version>."""
    return {"source": {"source": "github", "repo": "rsoman/vidhi-ai", "ref": f"v{version}"}}


def merge_settings(text: str, version: str) -> tuple[str, list[str]]:
    """text of .claude/settings.json with the harness's two entries added; notes on entries kept.

    The two entries are the vidhi marketplace (extraKnownMarketplaces.vidhi) and the enabled
    plugin (enabledPlugins["vidhi@vidhi"]). An entry the project already has is kept as it is,
    even if it differs, and a note names it; the health check then reports any difference.

    How:
    1. parse the file to learn what is there; anything but a JSON object stops with SetupError;
    2. for each missing entry, insert its text into the right object (_insert_member), never
       re-serialising the file, so every byte the project wrote stays (check C3);
    3. parse the result and compare it with the old data plus the new entries; any difference
       means the insert went wrong, and the merge stops instead of writing a broken file.
    """
    data = _load_object(text)
    expected: dict[str, Any] = json.loads(json.dumps(data))
    notes: list[str] = []
    wanted = vidhi_marketplace(version)
    for key, name, value in ((MARKETPLACES, "vidhi", wanted), (PLUGINS, PLUGIN_ID, True)):
        section = data.get(key)
        if section is None:
            text = _insert_member(text, _skip_space(text, 0), key, {name: value})
            expected[key] = {name: value}
        elif not isinstance(section, dict):
            raise SetupError(f"{CLAUDE_SETTINGS}: {key} must be an object; fix it, then run again.")
        elif name not in section:
            text = _insert_member(text, _member_value_start(text, key), name, value)
            expected[key][name] = value
        elif section[name] != value:
            notes.append(f"keeps its own {key}.{name} ({_describe(section[name])})")
    if json.loads(text) != expected:
        raise SetupError(f"Could not merge {CLAUDE_SETTINGS} safely; add the entries by hand.")
    return text, notes


def _describe(value: Any) -> str:
    """A short description of an existing entry for a note: its ref, or its value."""
    if isinstance(value, dict):
        source = cast(dict[str, object], value).get("source", {})
        if isinstance(source, dict) and "ref" in source:
            return f"ref {cast(dict[str, object], source)['ref']}"
    return json.dumps(value)


def _load_object(text: str) -> dict[str, Any]:
    """The file parsed as a JSON object, or SetupError saying what to fix."""
    try:
        data: Any = json.loads(text)
    except ValueError as error:
        raise SetupError(
            f"{CLAUDE_SETTINGS} is not valid JSON ({error}); fix it, then run again."
        ) from None
    if not isinstance(data, dict):
        raise SetupError(f"{CLAUDE_SETTINGS} must hold a JSON object; fix it, then run again.")
    return data  # pyright: ignore[reportUnknownVariableType]


def _skip_space(text: str, i: int) -> int:
    """The index of the first non-whitespace character at or after i."""
    while i < len(text) and text[i] in " \t\r\n":
        i += 1
    return i


def _skip_string(text: str, i: int) -> int:
    """The index just after the JSON string that starts at i (text[i] is its opening quote).

    A backslash always takes the next character with it, so an escaped quote does not end it.
    """
    j = i + 1
    while j < len(text):
        if text[j] == "\\":
            j += 2
            continue
        if text[j] == '"':
            return j + 1
        j += 1
    raise SetupError(f"{CLAUDE_SETTINGS}: a string never ends.")


def _skip_value(text: str, i: int) -> int:
    """The index just after the JSON value that starts at i.

    How: a string is skipped whole; an object or array by counting brackets, skipping strings
    inside so a brace in a string does not count; anything else (number, true, false, null) runs
    to the next comma, closing bracket or whitespace.
    """
    if text[i] == '"':
        return _skip_string(text, i)
    if text[i] in "{[":
        depth = 0
        j = i
        while j < len(text):
            if text[j] == '"':
                j = _skip_string(text, j)
                continue
            if text[j] in "{[":
                depth += 1
            elif text[j] in "}]":
                depth -= 1
                if depth == 0:
                    return j + 1
            j += 1
        raise SetupError(f"{CLAUDE_SETTINGS}: a bracket is never closed.")
    j = i
    while j < len(text) and text[j] not in ",}] \t\r\n":
        j += 1
    return j


@dataclass(frozen=True)
class _Member:
    """One member of a JSON object in the text: its key and where the key and value sit."""

    key: str
    key_start: int
    value_start: int
    value_end: int


def _members(text: str, open_index: int) -> tuple[list[_Member], int]:
    """The members of the object whose { is at open_index, and the index of its }.

    The file was already parsed, so its shape is valid; this only finds where things are.
    """
    members: list[_Member] = []
    i = _skip_space(text, open_index + 1)
    while text[i] != "}":
        key_end = _skip_string(text, i)
        key: str = json.loads(text[i:key_end])
        value_start = _skip_space(text, _skip_space(text, key_end) + 1)  # past the colon
        value_end = _skip_value(text, value_start)
        members.append(_Member(key, i, value_start, value_end))
        i = _skip_space(text, value_end)
        if text[i] == ",":
            i = _skip_space(text, i + 1)
    return members, i


def _member_value_start(text: str, key: str) -> int:
    """Where the value of the top-level member key starts. With a repeated key the last one
    counts, as it does for json.loads."""
    members, _ = _members(text, _skip_space(text, 0))
    return [member for member in members if member.key == key][-1].value_start


def _line_indent(text: str, index: int) -> str:
    """The whitespace at the start of the line that holds index."""
    start = text.rfind("\n", 0, index) + 1
    end = start
    while end < len(text) and text[end] in " \t":
        end += 1
    return text[start:end]


def _indent_unit(text: str) -> str:
    """One level of the file's indent: a tab if its lines are indented with tabs, else the
    smallest number of leading spaces on any line, else two spaces."""
    widths: list[int] = []
    for line in text.splitlines():
        if line.startswith("\t"):
            return "\t"
        stripped = line.lstrip(" ")
        if stripped and len(stripped) < len(line):
            widths.append(len(line) - len(stripped))
    return " " * min(widths) if widths else "  "


def _insert_member(text: str, open_index: int, key: str, value: Any) -> str:
    """text with `"key": value` added as the last member of the object whose { is at open_index.

    How: the layout follows the object's own. A multi-line object (or an empty one in a
    multi-line file) gets the member on a new line at its members' indent, in the file's line
    ending, with the value indented to match; a one-line object gets `, "key": value` on the
    same line. Nothing already in the text moves or changes.
    """
    members, close = _members(text, open_index)
    newline = "\r\n" if "\r\n" in text else "\n"
    unit = _indent_unit(text)
    multiline = "\n" in text[open_index:close] or (not members and "\n" in text)
    pair = f"{json.dumps(key)}: "
    if not multiline:
        rendered = pair + json.dumps(value)
        if members:
            at = members[-1].value_end
            return text[:at] + ", " + rendered + text[at:]
        return text[: open_index + 1] + rendered + text[open_index + 1 :]
    if members:
        indent = _line_indent(text, members[-1].key_start)
    else:
        indent = _line_indent(text, open_index) + unit
    body = json.dumps(value, indent=unit).replace("\n", newline + indent)
    rendered = indent + pair + body
    if members:
        at = members[-1].value_end
        return text[:at] + "," + newline + rendered + text[at:]
    outer = _line_indent(text, open_index)
    at = open_index + 1
    return text[:at] + newline + rendered + newline + outer + text[at:]
