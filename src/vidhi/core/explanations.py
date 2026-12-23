"""Finds Python functions, methods and classes that nobody explained."""

import ast
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import PurePosixPath

# Code in other languages, which the check names but does not read.
OTHER_CODE = frozenset(
    [
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mjs",
        ".cjs",
        ".vue",
        ".svelte",
        ".java",
        ".kt",
        ".swift",
        ".go",
        ".rs",
        ".rb",
        ".php",
        ".cs",
        ".c",
        ".h",
        ".cpp",
        ".hpp",
        ".scala",
        ".dart",
        ".sh",
        ".ps1",
        ".sql",
    ]
)
Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


@dataclass(frozen=True)
class Explained:
    """What a check of some files found: each place with no explanation, and each unread file."""

    missing: tuple[str, ...] = ()
    unread: tuple[str, ...] = ()


def is_code(path: str) -> bool:
    """Whether the check has something to say about this file."""
    kind = PurePosixPath(path).suffix.lower()
    return kind == ".py" or kind in OTHER_CODE


def check_explanations(files: Iterable[tuple[str, str]]) -> Explained:
    """Check these files, each a path and its text."""
    missing: list[str] = []
    unread: list[str] = []
    for path, text in files:
        kind = PurePosixPath(path).suffix.lower()
        if kind in OTHER_CODE:
            unread.append(f"Not checked: {path} (only Python is checked).")
        if kind != ".py":
            continue
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            unread.append(f"Not checked: {path} (Python cannot read it).")
            continue
        missing += [
            f"No explanation: `{found.name}` in {path}, line {found.lineno}. Add one line that "
            "says what it does."
            for found in _unexplained(tree)
        ]
    return Explained(tuple(missing), tuple(unread))


def _unexplained(tree: ast.Module) -> list[Definition]:
    """Every function, method and class with no docstring, in line order."""
    found = [
        node
        for node in ast.walk(tree)
        if isinstance(node, Definition)
        and not (ast.get_docstring(node) or "").strip()
        and not _is_typed_form(node)
    ]
    return sorted(found, key=lambda node: node.lineno)


def _is_typed_form(node: Definition) -> bool:
    """Whether this only repeats a function's types, for the type checker."""
    names = [ast.unparse(decorator) for decorator in node.decorator_list]
    return any(name.split(".")[-1] == "overload" for name in names)
