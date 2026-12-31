# 0006: Package layers for vidhi's Python code, enforced in CI

- **Status:** accepted (by merging the PR that added it), amended by 0014
- **Date:** 2026-12-15
- **Supersedes:** none

## Context

An independent review of `src/vidhi/` on 2026-12-15 (main at `a1a1ca6`) found the code well
tested (820 tests, 93% line coverage) and made of small functions, but with no structure above the
function:

- 31 modules sit flat in one folder. 14 of them mix command-line handling, use-case logic, pure
  rules and calls to git, GitHub or Claude.
- `step.py` is both the top-level orchestrator and the place that builds the GitHub client and
  reads approvers and tokens from the environment. Six modules import it inside a function to dodge
  a circular import, so a low-level module (`runrecord.py`) depends on the top-level one.
- Command-line modules are used as libraries by other modules (`step.py` imports from
  `ledgercli.py`, `export.py` from `metrics.py`).
- Git is run through five separate copies of the same subprocess code; GitHub is reached three ways
  (`github.py` over httpx, `ghsettings.py` through `gh`, `apptoken.py`), and nothing says which is
  which.
- vidhi breaks its own Python rules: environment reads in 9 modules ("one settings object"),
  63 `print` calls outside a CLI ("logging in services, never print"), 10 files over 300 lines.

Nothing caught this because the rules are checked only by a reviewer reading one diff, and vidhi's
own review step has not run on this repository. Each change looked fine on its own; the drift is
the sum. The same happens in any project the harness builds.

## Options considered

1. Leave the layout and rely on review. Free now, but the review that let this happen stays the
   only guard, and every v0.2.0 feature adds to the two biggest files (`step.py`, `ledgercli.py`).
2. Full hexagonal architecture: separate ports packages, a dependency injection container. Clean,
   but at about 8,600 lines it adds files and ceremony without making anything easier to find.
3. Five folders with one dependency rule, checked by a linter in CI. Most of the benefit of 2 for a
   fraction of the cost. Chosen.

Enforcement:

1. Review only. Already failed.
2. A hand-written test that walks imports. Works, but is our own code to maintain.
3. [import-linter](https://github.com/seddonym/import-linter) (version 2.17, Python 3.11 or
   later, BSD licence): declares layer contracts in `pyproject.toml` and fails CI on a wrong-way
   import. Chosen. Plus ruff rules that the linter already ships: `T20` (no `print` outside
   `cli/`), `C901` (complexity), `PLR0912`, `PLR0913`, `PLR0915` (branches, arguments,
   statements).

## Decision

`src/vidhi/` is split into five layers. A module may import only from its own layer or the layers
below it:

| Layer | Folder | Holds | May import |
|---|---|---|---|
| Entry points | `cli/` | argument parsing, exit codes, everything printed to the terminal | services, config, core |
| Use cases | `services/` | one use case per module: run a step, the gates, owner commands, the review, metrics, setup | config, adapters (their protocols and data types), core |
| Wiring | `config/` | every environment read, and the one module that builds the real clients | adapters, core |
| Outside systems | `adapters/` | one module per outside system: GitHub REST, GitHub CLI, the App token, git, the Claude CLI, files | core (data types only) |
| Rules | `core/` | pure rules and data: project settings, ledger, markers, run records, guard decisions, rule resolution | nothing above it |

- Only `cli/` prints or exits. Services return results or raise domain errors; the CLI turns them
  into messages and exit codes.
- Only `config/` reads the environment.
- Only `adapters/` runs a subprocess or makes a network call.
- Services depend on protocols, never on a concrete client; `config/wiring.py` is the one module
  that constructs `GitHubClient`, `GhCli`, the git runner and the Claude runner.
- vidhi's own release script moves out of the shipped package to `tools/release.py`.
- import-linter (dev dependency) checks the layer contract and the "core imports nothing above it"
  contract in CI. The ruff rules above join the lint selection. A file over 300 lines fails a CI
  check unless the file is listed, with its reason, in `pyproject.toml`.

The same idea becomes a generic rule for projects (`rules/core/architecture.md`), with a per-stack
section on how each stack enforces it.

## Consequences

- Easier: finding where an outside call happens (one folder), testing a use case without stdout
  capture, reusing a use case from a workflow, adding a gate or an owner command in one place.
- Harder: one large rename PR to review. Mitigated by keeping phase 1 to moves and import fixes
  only, reviewed with rename detection (`git diff -M`).
- The `harness-*` command names do not change, so the plugin's skills, hooks, workflows and every
  project are unaffected. `python -m vidhi.release` in `release.yml` changes to the new path.
- Any open feature branch (for example #25) must rebase onto the new layout. Accepted by the owner
  on 2026-12-15.
- New dev dependency: import-linter. Its style rule is the "Architecture" section of
  `rules/stack/python.md` (CLAUDE.md rule 4).
- Revisit if the package passes about 20,000 lines or gains a second front end (HTTP, a UI): then
  splitting `services/` by capability may pay off.
- The plan is [docs/plans/package-layers.md](../plans/package-layers.md).
