"""The kinds of test that setup writes into a new settings file, one for each language found."""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Language:
    """A filled-in kind of test, and the file that marks where such a project starts."""

    name: str
    files: tuple[str, ...]
    command: tuple[str, ...]
    junit: tuple[str, ...]
    markers: tuple[str, ...]


LANGUAGES = {
    "python": Language(
        "Python tests",
        ("test_*.py",),
        ("python", "-m", "pytest", "{path}"),
        ("--junitxml={junit}",),
        ("pyproject.toml", "setup.py", "setup.cfg", "Pipfile", "requirements.txt"),
    ),
    "typescript-react": Language(
        "TypeScript tests",
        ("*.test.ts", "*.test.tsx"),
        ("npx", "vitest", "run", "{path}"),
        ("--reporter=junit", "--outputFile={junit}"),
        ("package.json",),
    ),
}


def kind_tables(root: Path, stacks: tuple[str, ...], tests: tuple[str, ...]) -> str:
    """The settings text for the kinds of test of these languages, or nothing."""
    found = [LANGUAGES[stack] for stack in stacks if stack in LANGUAGES]
    return "".join(_table(root, language, _folder(root, language, tests)) for language in found)


def _folder(root: Path, language: Language, tests: tuple[str, ...]) -> str:
    """The test folder that already holds such tests; else the first one inside a project of
    this language; else a tests folder in such a project; else the first one named."""
    for folder in tests:
        if any(any((root / folder).rglob(pattern)) for pattern in language.files):
            return folder
    for folder in tests:
        if _working_folder(root, language, folder) != ".":
            return folder
    for marker in language.markers:
        for found in sorted(root.glob(f"*/{marker}")):
            return f"{found.parent.name}/tests/"
    return tests[0] if tests else "tests/"


def _working_folder(root: Path, language: Language, folder: str) -> str:
    """The nearest folder at or above the tests where such a project starts."""
    parts = Path(folder).parts
    for length in range(len(parts), 0, -1):
        here = Path(*parts[:length])
        if any((root / here / marker).is_file() for marker in language.markers):
            return here.as_posix()
    return "."


def _table(root: Path, language: Language, folder: str) -> str:
    """One [[runners]] table."""
    values = {
        "name": language.name,
        "prefix": folder,
        "cwd": _working_folder(root, language, folder),
        "files": language.files,
        "command": language.command,
        "junit": language.junit,
    }
    lines = "".join(f"{key} = {json.dumps(value)}\n" for key, value in values.items())
    return f"\n[[runners]]\n{lines}"
