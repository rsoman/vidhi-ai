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

## Architecture

The layers of the architecture rule, as packages under `src/<package>/`:

| Layer | Package | Notes |
|---|---|---|
| Entry points | `cli/`, `api/` | argument parsing, routes, exit codes, everything printed |
| Use cases | `services/` | one use case per module; depend on `Protocol`s, not concrete clients |
| Configuration | `config/` | the one settings object and the module that builds the real adapters |
| Adapters | `adapters/` | `subprocess`, `httpx`, database and file access live only here |
| Core | `core/` | pure functions, frozen dataclasses, domain errors |

- **B** import-linter checks the layer order and that `core` imports nothing above it, in CI
  (`uv run lint-imports`). Contracts live in `pyproject.toml`.
- **B** No import inside a function to avoid a cycle.
- **B** ruff selects `T20` (no `print` outside `cli/`), `C901` (complexity at most 10),
  `PLR0912`, `PLR0913`, `PLR0915` and `PLR0917` (at most 5 arguments, and at most 5 positional;
  more must be keyword-only, so every call names them). An exception is a per-line `noqa` with a comment saying why.
- **B** A source file over 300 lines fails a test unless `pyproject.toml` lists it with the reason
  it is still long. The list only shrinks.
- **B** pytest turns warnings into errors (`filterwarnings = ["error"]`): fix the warning, do not
  filter it, unless a comment names the outside library that raises it.

## Design

- **N** Start with a function and a frozen dataclass. Use a class when data and the work on it
  belong together.
- **N** Ask for a `Protocol` where a caller needs one; use inheritance only to share real
  behaviour, and prefer passing an object in.
- **N** A choice between cases is a `match` or a dictionary of functions before it is a class
  hierarchy.

## Code

- **B** Python 3.12 or later, modern syntax: `list[str]`, `X | None`, `match` where it reads
  better.
- **B** Type every function signature. No `Any` and no `# type: ignore` without a comment saying
  why.
- **B** Every module, class and function has a docstring (the readable-code rule).
- **B** Data crosses layer boundaries as dataclasses or Pydantic models, never loose dicts.
- **B** No bare `except`. Raise domain errors; translate them at the edge (HTTP, CLI).
- **B** Errors are told apart by their class, never by matching the message text.
- **B** Code that branches on a fixed set of kinds (an `Enum`, a `Literal`, a union) ends with
  `case _: assert_never(value)`, so the type check fails when a new kind is not handled.
- **B** A Pydantic model for outside input forbids unknown fields (`extra="forbid"`).
- **N** Independent async calls run together in an `asyncio.TaskGroup`.
- **B** `logging` in services, never `print` (a CLI's own output is fine).
- **N** `async` only for I/O, and nothing blocking inside an `async` function.
- **N** Prefer plain functions and frozen dataclasses. Modules named for what they do, not
  `utils.py`.
- **B** Configuration goes through one settings object; no `os.environ` reads scattered in the
  code.
