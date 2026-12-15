# Plan: package layers, technical design

Technical plan for [ADR 0006](../adr/0006-package-layers-and-import-check.md). There is no spec:
nothing a user or a project sees changes (owner's decision, 2026-12-15). Engineer voice.

## Contract

Unchanged. Every `harness-*` command keeps its name, arguments, output and exit codes. The tests
are the contract: they keep passing with only their import lines changed. No test is weakened,
skipped or rewritten for behaviour.

## Changes

Three PRs, in order, each green on its own. At least 10 minutes between opening them.

### Phase 1: folders, names and wiring (moves and import fixes only)

Target layout. Today's module in brackets where it is renamed or split.

```
src/vidhi/
  cli/        step.py  ledger.py  review.py  hook.py  test_guard.py  metrics.py  export.py
              walkthrough.py  doctor.py  init.py  rules.py  secret_scan.py
  services/   run_step.py  gates.py  owner_commands.py  review.py  fix_loop.py (loopstop)
              red_check.py (redcheck)  test_guard.py (testguard)  metrics.py  export.py
              walkthrough.py  doctor.py  setup.py (setupcmd, setupfiles)
  core/       project.py  ledger.py  markers.py  run_record.py (runrecord)  guard.py  rules.py  owner.py
              evidence.py  paths.py  secrets.py (secretscan mask)  steps.py (STEP_ROLES and friends)
              constants.py (labels, variable names)
  adapters/   github_rest.py (github)  github_cli.py (ghsettings: the gh runner)  app_token.py
              (apptoken)  git.py (gitdiff, and the five copies of the git runner)  claude_cli.py
              transcripts.py (transcript)  settings_json.py (the JSON editor from setupfiles)
              launcher.py  metrics_source.py (metricsource)
  config/     env.py  wiring.py
tools/        release.py   (out of the shipped package)
```

Phase 1 does only these:

1. `git mv` each module to its folder and new name; add `__init__.py` per folder.
2. Fix every import in `src/` and `tests/` (about 140 lines), the 3 test patches that name a module
   by string, `pyproject.toml` entry points and `release.yml`.
3. Add `config/env.py` (`approvers`, `trusted_accounts`, the token lookup, every variable name) and
   `config/wiring.py` (`client_for` and the other constructors), moved out of `step.py` and
   `review.py`. Delete the six imports done inside functions.
4. Add `adapters/git.py` with one `run_git(repo, *args)`; the five private copies call it.
5. Add `adapters/claude_cli.py`: building the `claude -p` command line and running it, moved
   out of `run_step`.

A module that mixes layers goes, for now, to the folder of its main job, with a note in the PR of
what phase 2 splits out. The layer contract is added in phase 1 but lists those modules as known
exceptions, so CI is green and the list can only shrink.

### Phase 2: split the mixed modules

- `step.py`: `cli/step.py` (arguments, messages, exit codes), `services/run_step.py` (the
  orchestration, reading like a table of contents), `services/gates.py`, `core/steps.py`.
- `ledgercli.py`: `cli/ledger.py` and `services/owner_commands.py` (block, uphold, dismiss, mark
  ready, the disputed label).
- `review.py`, `metrics.py`, `export.py`, `walkthrough.py`, `doctor.py`, `testguard.py`,
  `setupcmd.py`, `secretscan.py`, `rules.py`: the `main()` and argument parsing to `cli/`, the rest
  to `services/` or `core/`.
- `setupfiles.py`: the JSON editor to `core/json_text.py` (pure string functions, no I/O, so core
  rather than an adapter); the conversation to `cli/setup.py`.
- `ghsettings.py`: the `gh` runner stays an adapter; the wanted ruleset and the checks go to
  `services/`.
- Every `print` and `sys.exit` outside `cli/` becomes a return value or a domain error that the
  CLI turns into the same message and exit code as today. Services return a
  `core/outcome.Outcome` (the lines to print, each marked stdout or stderr, and the exit code);
  `cli/output.py` is the only place that prints it and exits.
- The known-exception list in the layer contract is emptied.

### Phase 3: patterns and polish

- Owner commands as a registry: one table of command, who may give it, and its handler, used by
  the gates, the ledger, the test guard and the guard's blocked-text check.
- Gates as a chain: a list of small functions, each returning a refusal or nothing.
- A run context object: the project, GitHub client, Claude, approvers, trusted accounts and
  folders that a step, a review and the test guard all take today as separate arguments. Most
  per-line exceptions to the argument limit go with it.
- Labels and variable names from `core/constants.py`.
- As built: the command table is `core/commands.py` (command, whether ids follow, what it does).
  It holds no handlers: the handlers live in services and core cannot import them. The run
  context object goes in its own PR after this one, to keep each review small.
- As built: the run context is two objects. `core/context.PrContext` (project, GitHub client,
  approvers, trusted accounts) is what every PR operation works with; `services/run_step.ClaudeRun`
  (the Claude runner, rules folder, checkout, plugin folder, place) is how a step starts Claude.
  A requested ledger move is a `FindingMove`. Six of the 13 argument-limit exceptions go; the 7
  left are entry points and records whose arguments are not shared (setup, the hook, the rules
  command, the launcher, the run record).
- Docstring sweep (owner's decision, 2026-12-15): remove spec, AC, plan and ADR numbers from
  docstrings and comments; keep what the code does, why, and how. Traceability stays in the test
  tags (`@AC3`), the plans and the PRs.
- `release.py` to `tools/`.
- As built: the docstring sweep covers `src/` only. Tests keep their AC references, because the
  tests are grouped by criterion and the references are the traceability the plan keeps. `release.py`
  did not move: `setup_files` uses its stamp patterns at run time, so it needs a split
  (stamp patterns to `core/`, the release command to `cli/`) rather than a move; it stays listed
  as a T20 exception until then.
- Turn on the size and complexity checks with today's offenders listed; each listed file has a
  reason.

### Checks added to CI

- import-linter, two contracts in `pyproject.toml`: a `layers` contract
  (`cli` > `services` > `config` > `adapters` > `core`) and a `forbidden` contract that `core`
  imports nothing from the other four.
- ruff: add `T20`, `C901` (max complexity 10), `PLR0912`, `PLR0913`, `PLR0915` to the selection,
  with `T20` ignored in `cli/` and `tools/` only. Today `src/` has 63 `print`, 14 functions with too
  many arguments, 4 too complex and 2 with too many branches; phase 2 removes the prints, the rest
  are listed per line with a reason or fixed.
- A file-size check in `ci.yml`: a Python file in `src/` over 300 lines fails unless
  `pyproject.toml` lists it with a reason.
- As built in phase 3: the size check is a test (`tests/test_file_size.py`) that CI already runs,
  reading `[tool.vidhi.file-size]`; a listed file that is gone or back under the limit also fails,
  so the list only shrinks. ruff also selects `PLR0917` (at most 5 positional arguments) next to
  `PLR0913`. pytest turns warnings into errors (`filterwarnings = ["error"]`).

## Checks

- C1 The full test suite passes after each phase. Tests change only their import lines and, where
  output moved from `print` to a returned `Outcome`, how they read that output; no assertion is
  removed or loosened (owner, 2026-12-15). For the run context object, tests may also change how
  they call the functions that take it (owner, 2026-12-15).
- C2 `harness-*` commands keep their names (`pyproject.toml` diff shows only module paths).
- C3 import-linter passes; from phase 2 on, with no known exceptions.
- C4 No `os.environ` outside `config/`; no `subprocess` or `httpx` outside `adapters/`; no
  `print` or `sys.exit` outside `cli/` (grep in the PR body, then enforced by the checks above).
- C5 `docs/system/architecture.md` and `technical-design.md` name the new paths in the same PR.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] Red evidence: exempt, no behaviour changes (testing rule, "Strict TDD").
- [ ] Coverage stays at or above today's 93% line coverage.
