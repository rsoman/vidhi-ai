# Plan 063: The tests the harness runs get no keys, technical design

Plan for `specs/063-test-runs-get-no-keys.md`. It also holds the design that plans 064, 065 and 066
share: how the harness runs project code.

## The problem

The harness runs tests the team wrote, with its own settings. A test can read the GitHub token and
the Claude sign-in, then send them anywhere. Two places run tests today: the check that a new test
fails first (`services/red_check.py`) and the fix proof (`services/fix_loop.py`). Each builds its
own environment, and they differ: the fix proof passes the agent's token on.

## How it works

One part of the harness, the **test runner**, runs every test for both callers. A caller hands it
a commit and some test files, and gets back one report per file, or why it stopped.

```mermaid
flowchart TD
  caller[Red check or fix proof] --> copy[Export the commit to a temporary folder]
  copy -->|computer| local[Run the file: empty home, basic settings only]
  copy -->|GitHub| prep[Install container: network on, no keys,<br/>new one-commit repository, install command]
  prep --> run[Test container per file: no network, not root,<br/>512 processes, 4 GB, 10 minutes]
  run --> report[Read the report: ordinary file, at most 10 MB]
  local --> report
  report --> verdict[Caller judges the report]
```

1. **On a computer** the tests run where they run today (the checkout, or a temporary worktree
   for another commit), so installed packages are there. Only the environment changes: an empty
   home and the basic settings. Steps 2 to 5 are GitHub only.
2. The harness writes the commit's files into a new folder with `git read-tree` and
   `git checkout-index` on a temporary index. No git hook runs, and a branch cannot leave files out
   the way it can with `git archive` (`export-ignore`). The fix proof then writes the new test into
   the copy of the commit before the fix.
3. There is one folder per kind of test and copy, so two images never share installed packages.
   The install container makes it a one-commit repository and runs the install command. Both
   containers run as the runner's user, with a writable home of their own.
4. Each test file runs in a fresh container with that folder, no network, and only the fixed
   values from the settings. The report goes to a second folder.
5. The harness reads only that report, after checking it is an ordinary file of at most 10 MB. It
   never follows a link and never runs anything from either folder. Both are then deleted. A run
   past its time is ended with `docker kill`, and the harness asks Docker whether memory ran out:
   in a trial, a child killed for memory left the exit code at 0.

Before the team starts a step that can run tests, the harness checks that each kind has an image
with a digest, that Docker works and that each image can be fetched and has git. So a setup problem
costs no Claude time.

## Approaches

**Where the installed packages go.**

| Way | For | Against |
|---|---|---|
| A folder of this check, shared by the install and test containers | Plain, nothing to create or clean beyond one folder | The files sit on the runner's disk, though nothing there runs them |
| A Docker volume | Never a file the runner can see | A first container as root to set the owner, and volume clean-up |
| Build a new image with the packages | Fast test runs | A build step, and the image must be removed; slow for one use |

**One container per check or per file.** One per check is faster. Per file gives the 10 minute
limit and the memory verdict to the right file, and one file cannot leave a process behind for the
next. The cost is one container start per file, not measured.

## The choice

A folder per kind and copy, and a fresh container per test file. A trial on a runner ran Node and Playwright this way, as the runner's user. What is given up: a test file can change
the installed packages and so affect a later file of the same check. It can only spoil the verdict
on the team's own tests, and the two copies of a fix proof are never shared.

ADR 0011 says the install result stays in the container's own storage. A shared folder differs, so
the ADR record written with #221 says so.

## Design

| Part | One job |
|---|---|
| `core/test_runs.py` | The words: a run request, a result (report, stopped by time or memory, or a problem), the limits and the messages |
| `services/test_runner.py` | One check: copy, install once, run each file, clean up. The only thing both callers use |
| `services/test_settings.py` | On GitHub, reads the settings from the default branch through the GitHub API and parses the text with `core/project.py` |
| `adapters/docker.py` | The only code that calls `docker`. Options are list items, never a shell line |
| `adapters/local_runs.py` | The same interface on a computer: a plain process with an empty home |
| `adapters/registry.py` | Asks an image registry for a tag's digest and build date (setup and health check) |
| `config/wiring.py` | Picks container or local, from `GITHUB_ACTIONS` |

Choosing once, in wiring, means neither caller knows where a test ran. Services (065) are added
inside the container runner and nowhere else.

**Settings.** A default image, and per kind of test an image and an install command:

```toml
[tests]
image = "ghcr.io/astral-sh/uv:python3.12-bookworm@sha256:..."

[[runners]]
prefix = "tests/"
cwd = "."
install = ["uv", "sync", "--locked"]
command = ["uv", "run", "--no-sync", "pytest", "{path}"]
junit = ["--junitxml={junit}"]
```

On GitHub the runner takes images and commands from `services/test_settings.py`, not from the
checkout, so a change in the branch being tested has no effect. `harness-ledger` uses the same.

**Time.** One check gets 25 minutes in all, inside the limit for one file (10) and for an install
(15). That keeps a fix proof, started with `harness-ledger check` inside a Claude command, under the
command limit, which the harness sets to 30 minutes, both the default and the most (`BASH_DEFAULT_TIMEOUT_MS`, `BASH_MAX_TIMEOUT_MS`), because the default is shorter than a check. The job limit in
`step.yml` and `review.yml` goes from 60 to 90 minutes. This total is a limit the spec does not
name; a run stopped by it is reported as stopped by time.

**Which way is used.** `config/wiring.py` picks containers when `GITHUB_ACTIONS` is `true`, or when `VIDHI_ISOLATE` is set. The harness gives the team run that variable only when it is itself on GitHub, so `harness-ledger` there uses containers too and a team run on a computer does not. A team member's own `pytest` run is not changed. The harness's own tests clear both
variables.

**Where this stops short until #221.** Until then the team's shell holds the keys and can call
Docker itself. This plan protects what the harness starts, as the spec says.

## What could break it

| Change | Effect | Answer |
|---|---|---|
| A tool that installs outside the project folder | Tests cannot find it | Documented: install into the project folder. A real case would add a second shared folder |
| GitHub's runner drops Docker | No test runs | Steps stop with the message of AC8; unlikely |
| Tests that need the project's history | They fail in the one-commit copy | Accepted, out of scope in the spec |
| Larger projects pass the 10 or 15 minute limits | The step stops | The limits are constants in one place; settings only when a project needs it |
| Running on Bitbucket or another host | Docker commands stay, the GitHub check changes | Only `config/wiring.py` decides |

## Promises

1. No test the harness starts is handed a key, on a computer or on GitHub (AC1).
2. On GitHub no test runs outside a container, whatever fails (AC2, AC7, AC8).
3. The harness reads nothing from a run but a checked report (AC3).
4. A stopped run never counts as red or as proof (AC9).
5. The pull request cannot change how its tests run (AC5).

## Tests

- AC1, Promise 1: keys and a marker file planted; a test prints its environment and home.
- AC2, Promise 2: a CI job on a real runner runs the made-up-key and no-network checks (AC12).
- AC3, Promise 3: a link and a file over 10 MB where the report goes; a settings file written.
- AC4: two kinds, install commands that count their runs.
- AC5, Promise 5: the branch changes the image; the default branch's is used.
- AC6 to AC8, Promise 2: missing image, no digest, unknown digest, no git, failing install,
  no Docker. No Claude is started.
- AC9, Promise 4: a sleeping test and a test that takes too much memory.
- AC10, AC13: setup and health check against a fake registry.
- AC11: release notes.

Container behaviour is tested against real Docker in CI (skipped where there is none). The command
lines are also tested with a fake `docker`.

## Contract

The runner's result for one file: the report text or none, and one of: ran, stopped by time,
stopped by memory, or not run with a reason. Messages are those of the spec's proof table.

## Changes

- New: the files in Design.
- `services/red_check.py`, `services/fix_loop.py`: use the test runner, lose their own environment
  and worktree code.
- `core/project.py`: `[tests] image`, runner `image` and `install`.
- `services/run_step.py`, the gates and the review flow: the check before the team starts.
- `tests/conftest.py`: clear `GITHUB_ACTIONS` and `VIDHI_ISOLATE` (first pull request).
- `services/team_env.py`: on GitHub set `VIDHI_ISOLATE`; set the command limit. A test covers both places.
- `cli/setup.py`, `services/doctor.py`, `project-template/`, setup guide, `step.yml`, `review.yml`.
- `.harness/project.toml` of vidhi-ai (pull request 2, which the owner approves): name its image and install command. One test fails offline
  in a container (`test_launcher`, a rebuild check) and needs a fix or a clear skip.
- No new Python dependency.

## Build order

One stacked pull request each, in this order. Each names its base.

1. Test runner with the local way; both callers use it; no keys on any computer (AC1, AC9 time).
2. Container way, settings and the checks before a step (AC2 to AC9, AC12).
3. Setup, health check, image age, guide, release notes (AC10, AC11, AC13).
4. Plan 064. 5. Plan 065. 6 onwards. Plan 066.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
