# Python

Applies to every Python folder of the project. Shared rules are in the core rules.
**B** = blocking, **N** = non-blocking.

## Tooling

| Job | Tool | Command |
|---|---|---|
| Packages and venv | uv | `uv add <pkg>`, `uv add --dev <pkg>`, `uv sync` |
| Lint | ruff | `uv run ruff check .` |
| Format | ruff | `uv run ruff format .` |
| Types | pyright | `uv run pyright` (strict for `src/`) |
| Tests | pytest + pytest-bdd | `uv run pytest` |

Never edit `uv.lock` by hand; commit it with any dependency change.

## Code

- **B** Python 3.12 or later, modern syntax: `list[str]`, `X | None`, `match` where it reads
  better.
- **B** Type every function signature. No `Any` and no `# type: ignore` without a comment saying
  why.
- **B** Every module, class and function has a docstring (the readable-code rule).
- **B** Data crosses layer boundaries as dataclasses or Pydantic models, never loose dicts.
- **B** No bare `except`. Raise domain errors; translate them at the edge (HTTP, CLI).
- **B** `logging` in services, never `print` (a CLI's own output is fine).
- **N** `async` only for I/O, and nothing blocking inside an `async` function.
- **N** Prefer plain functions and frozen dataclasses. Modules named for what they do, not
  `utils.py`.
- **B** Configuration goes through one settings object; no `os.environ` reads scattered in the
  code.
