# 0014: Entry points never import adapters

- **Status:** accepted (by merging the PR that adds it)
- **Date:** 2026-12-31
- **Supersedes:** none (amends 0006)

## Context

ADR 0006 lets a layer import from any layer below it, so `cli/` may import `adapters/`. In practice
16 of the 33 files in `cli/` call outside systems themselves or build their clients, and business
rules collect around those calls. The owner wants the command line to work like a backend
controller: gather input, call a service, show what came back. The layer check cannot see this.

## Options considered

1. `cli/` imports only `services/`. The strictest, but the command line still needs the data types
   in `core/` that services return, and the real clients built in `config/`. Passing both through
   `services/` adds code that does nothing.
2. `cli/` never imports `adapters/`, checked in CI, with the imports that break it today listed as
   exceptions that may only be removed. New code is covered at once. Chosen.
3. Clean all 16 files first, then turn the check on. No exceptions, but nothing is checked until a
   large refactor lands.

## Decision

`cli/` may import `services/`, `config/` and `core/`, never `adapters/`. The real clients are built
in `config/wiring.py`, as ADR 0006 already says. import-linter checks the direct imports in CI;
an entry point still reaches adapters through services. The imports that broke the rule on
2026-12-31 are listed in `pyproject.toml`; the list only shrinks
([issue #359](https://github.com/rsoman/vidhi-ai/issues/359)).

## Consequences

- A new command cannot call an outside system or build a client itself.
- This departs from "no exceptions" for the layer check until the list is empty.
- import-linter fails when a listed import no longer exists, so a fixed line has to be removed. It
  cannot stop someone adding a line; review does that.
