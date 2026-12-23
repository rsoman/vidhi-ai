"""Finds Python functions, methods and classes that nobody explained."""

import ast
import textwrap
from collections.abc import Iterable, Iterator, Mapping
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


def check_explanations(
    files: Iterable[tuple[str, str]], before: Mapping[str, str] | None = None
) -> Explained:
    """Check these files, each a path and its text. before holds the earlier text of the files
    that had one; code whose own lines are the same there is left alone."""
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
            old = _own_lines_of((before or {}).get(path, ""))
        except (SyntaxError, ValueError):
            unread.append(f"Not checked: {path} (Python cannot read it).")
            continue
        missing += [
            f"No explanation: `{found.name}` in {path}, line {found.lineno}. Add one line that "
            "says what it does."
            for found in _unexplained(tree, text, old)
        ]
    return Explained(tuple(missing), tuple(unread))


def _unexplained(tree: ast.Module, text: str, old: set[tuple[str, str]]) -> list[Definition]:
    """Every new or changed function, method and class with no docstring, in line order."""
    lines = text.split("\n")
    found = [
        node
        for name, node in _definitions(tree)
        if not (ast.get_docstring(node) or "").strip()
        and not _is_typed_form(node)
        and (name, _own_lines(node, lines)) not in old
    ]
    return sorted(found, key=lambda node: node.lineno)


def _definitions(tree: ast.AST, inside: str = "") -> Iterator[tuple[str, Definition]]:
    """Every function, method and class with its full name, such as Box.open."""
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, Definition):
            yield f"{inside}{node.name}", node
            yield from _definitions(node, f"{inside}{node.name}.")
        else:
            yield from _definitions(node, inside)


def _own_lines(node: Definition, lines: list[str]) -> str:
    """The text of this definition without the definitions inside it and without blank lines,
    shifted to the left edge."""
    mine = set(range(_first_line(node), (node.end_lineno or node.lineno) + 1))
    for _, inner in _definitions(node):
        mine -= set(range(_first_line(inner), (inner.end_lineno or inner.lineno) + 1))
    kept = (lines[number - 1].rstrip() for number in sorted(mine))
    return textwrap.dedent("\n".join(line for line in kept if line))


def _first_line(node: Definition) -> int:
    """Where a definition starts, its decorators included."""
    return min([node.lineno, *(decorator.lineno for decorator in node.decorator_list)])


def _own_lines_of(text: str) -> set[tuple[str, str]]:
    """The name and own lines of every definition in the earlier text; nothing when Python cannot
    read it."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return set()
    lines = text.split("\n")
    return {(name, _own_lines(node, lines)) for name, node in _definitions(tree)}


def _is_typed_form(node: Definition) -> bool:
    """Whether this only repeats a function's types, for the type checker."""
    names = [ast.unparse(decorator) for decorator in node.decorator_list]
    return any(name.split(".")[-1] == "overload" for name in names)
