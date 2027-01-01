"""What harness-init finds in a repository and the files it would write. It asks no questions and
calls no GitHub.
"""

import json
import re
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, cast

from vidhi.adapters.git import run_git
from vidhi.core.json_text import JsonTextError, insert_member, member_value_start, skip_space
from vidhi.release import STAMPS, restamp
from vidhi.services.setup_kinds import kind_tables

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
    """What was found in the repository, offered as defaults."""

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
    checks: tuple[str, ...] = ()


@dataclass(frozen=True)
class FileChange:
    """What happens to one template file: added, merged or kept."""

    path: str
    action: str
    content: str
    note: str = ""


def git_toplevel(folder: Path) -> Path | None:
    """The top folder of the repository, or None."""
    try:
        output = run_git(folder, "rev-parse", "--show-toplevel")
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(output.strip())


def remote_url(root: Path) -> str:
    """The address of the origin remote, or ""."""
    try:
        return run_git(root, "remote", "get-url", "origin").strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def other_remote_url(root: Path) -> str:
    """The address of the first remote, whatever its name, or ""."""
    try:
        names = run_git(root, "remote").split()
        return run_git(root, "remote", "get-url", names[0]).strip() if names else ""
    except (OSError, subprocess.CalledProcessError):
        return ""


def remote_repository(root: Path) -> str:
    """owner/name of the origin remote when it is on GitHub, else "" (the command then asks)."""
    try:
        output = run_git(root, "remote", "get-url", "origin")
    except (OSError, subprocess.CalledProcessError):
        return ""
    found = GITHUB_REMOTE.search(output.strip())
    return f"{found.group(1)}/{found.group(2)}" if found else ""


def find_defaults(root: Path) -> Found:
    """Look at the repository and work out the answers to suggest."""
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


def has_node_project(root: Path) -> bool:
    """Whether the top folder or one below holds a JavaScript or TypeScript project."""
    markers = ("package.json", "tsconfig.json")
    return any((folder / name).is_file() for folder in (root, *_folders(root)) for name in markers)


def _stacks_in(folder: Path) -> list[str]:
    """The languages and frameworks a folder's files point to."""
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
    """Every stack a project can name."""
    names: set[str] = set()
    for folder in (rules_dir / "stack", root / ".harness" / "rules" / "stack"):
        if folder.is_dir():
            names |= {p.stem for p in folder.glob("*.md") if not p.name.endswith(".extra.md")}
    return tuple(sorted(names))


def template_dir() -> Path | None:
    """The folder of the project template, or None."""
    # This module sits one folder below the package root (vidhi/<layer>/), so go up twice.
    package = Path(__file__).resolve().parents[1]
    for folder in (package / "_template", package.parents[1] / "project-template"):
        if folder.is_dir():
            return folder
    return None


def plan_files(root: Path, template: Path, answers: Answers, version: str) -> list[FileChange]:
    """What would happen to each template file, without writing anything."""
    changes: list[FileChange] = []
    for path in sorted(p for p in template.rglob("*") if p.is_file()):
        relative = path.relative_to(template).as_posix()
        content = stamp(relative, path.read_text(encoding="utf-8"), version)
        if relative == PROJECT_SETTINGS:
            content = fill_project_settings(content, answers)
            content += kind_tables(root, answers.stack, answers.tests)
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
    """A template file's text with the running version filled in."""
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
    """The project settings file with the answers filled in and its comments kept."""
    replacements = (
        (r'^id = ".*"$', f"id = {json.dumps(answers.project_id)}"),
        (r'^repository = ".*"$', f"repository = {json.dumps(answers.repository)}"),
        (r"^forbidden = \[.*\]$", f"forbidden = {_toml_list(answers.protected)}"),
        (r"^tests = \[.*\]$", f"tests = {_toml_list(answers.tests)}"),
        (r"^required_checks = \[.*\]$", f"required_checks = {_toml_list(answers.checks)}"),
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
    """Write the added and merged files and return their paths."""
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
    """Add the harness's two entries to the Claude Code settings, leaving the project's own text as
    it is.
    """
    try:
        return _merge(text, version)
    except JsonTextError as error:
        raise SetupError(f"{CLAUDE_SETTINGS}: {error}") from None


def _merge(text: str, version: str) -> tuple[str, list[str]]:
    """merge_settings without the error wrapping; see there."""
    data = _load_object(text)
    expected: dict[str, Any] = json.loads(json.dumps(data))
    notes: list[str] = []
    wanted = vidhi_marketplace(version)
    for key, name, value in ((MARKETPLACES, "vidhi", wanted), (PLUGINS, PLUGIN_ID, True)):
        section = data.get(key)
        if section is None:
            text = insert_member(text, skip_space(text, 0), key, {name: value})
            expected[key] = {name: value}
        elif not isinstance(section, dict):
            raise SetupError(f"{CLAUDE_SETTINGS}: {key} must be an object; fix it, then run again.")
        elif name not in section:
            text = insert_member(text, member_value_start(text, key), name, value)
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
