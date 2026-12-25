# Plan 064: Any test tool by settings, technical design

Plan for `specs/064-any-test-tool-by-settings.md`. It builds on the test runner of plan 063.

## The problem

Which files are tests, and which failures are good ones, are fixed in code. A project that adds
browser tests named `login.spec.ts` gets "no new tests", and no setting changes that. Worse, a
report that holds no test at all passes today.

## How it works

Each kind of test in the settings says four more things, and one rule judges every report.

```mermaid
flowchart LR
  files[Changed files] --> match{Name fits a kind<br/>and in its folders?}
  match -->|in no folder| fail1[Step fails and names it]
  match -->|yes| run[Test runner] --> judge{Judge the report<br/>with the kind's marks}
  judge -->|no report, no test,<br/>or unexpected| fail2[Step fails and says why]
  judge -->|expected| ok[Carry on]
```

One function reads a report into passed, failed and skipped tests and says whether each failure
is an expected one. The two callers apply their own rule to it:

- **Red check** (as today): every new test must fail in an expected way. Tests that were already in
  the file are left out.
- **Fix proof:** before the fix, at least one test fails and every failure is an expected one.
  Passing tests are ignored, because a bug test is often added to a file that already has tests.
  After the fix the report holds at least one test and no failure. Today only the exit code counts,
  so a file that does not load passes as proof.

**Facts checked (2026-12-25).** vitest reports a thrown `TypeError` as a failure, like a failed
check, and tells them apart only by `type`. Playwright reports `type="FAILURE"` for both in 1.55 to
1.58; from 1.59 (checked locally, not on a runner) a failed check is `type="expect.toBe"` and a thrown error is an `<error>` with
`type="TypeError"`. So the browser example needs Playwright 1.59 or later, and says so.

## Approaches

| Way | For | Against |
|---|---|---|
| Marks in the settings, matched on the start of the type or message | Plain, any JUnit tool, no code per tool | The owner must know what the tool writes |
| A plug-in per test tool | Knows each tool | New code for each tool, which the issue asks to avoid |
| Accept any failure | Nothing to set | A broken setup counts as a good red |

## The choice

Marks in the settings, matched on the start of the type or the message, ignoring case. The defaults are the types `AssertionError` and `NotImplementedError` and the messages `AssertionError`, `NotImplementedError`, `assert ` and `expected `. pytest writes no type, so the names must be in both lists for a project that changes nothing to keep its results. Given up: a tool whose report does not tell a failed check from
a crash (old Playwright) cannot be judged.

## Design

| Part | One job |
|---|---|
| `core/project.py` | Reads and checks a kind of test: `name`, `files`, `expected_types`, `expected_messages`, `errors_expected`, `env` |
| `core/test_verdict.py` (new) | Pure: report plus kind gives each test's verdict. Moved out of `red_check.py` |
| `core/test_files.py` (new) | Pure: changed files plus kinds gives (file, kind), and the files in no folder |
| `services/red_check.py`, `fix_loop.py` | Ask those two; no rules of their own |

```toml
[[runners]]
name = "browser tests"
prefix = "e2e/"
cwd = "."
files = ["*.spec.ts"]
command = ["npx", "playwright", "test", "{path}", "--reporter=junit"]
env = { PLAYWRIGHT_JUNIT_OUTPUT_NAME = "{junit}" }
expected_types = ["expect.", "AssertionError"]
expected_messages = ["expect("]
errors_expected = true
```

`env` holds fixed values only. `{junit}` may be in `junit` or in `env`; today's loader demands it
in `junit`, so that check changes. The refused names of AC4 are one list in `core/`.

## What could break it

| Change | Effect | Answer |
|---|---|---|
| A tool changes what it writes, as Playwright did | Good reds are refused | The message shows what was reported, so the owner fixes the setting |
| A tool that writes no JUnit | Cannot be used | Accepted; it needs a converter (spec) |
| Two kinds share a folder and a name | The first listed wins | As today |
| A kind needs values from a secret | Not possible | On purpose: tests get no secrets |

## Promises

1. A project that changes no setting gets the same verdicts as today, apart from AC3, AC7, AC8 and
   AC11.
2. A new kind of test needs settings only.
3. A run with no test, or no report, never passes.
4. No refused name reaches a test.

## Tests

- AC1, Promise 2: a `*.spec.ts` kind is found and judged.
- AC2, Promise 1: today's red check tests run unchanged.
- AC3: a test in no folder; no new test.
- AC4, Promise 4: each refused name; `{junit}` in `env`; a value changed in the branch.
- AC5, AC6: saved vitest and Playwright reports, with and without `errors_expected`.
- AC7, AC8, Promise 3: an empty report; a wrong report path.
- AC9, AC10: setup output; health check on empty lists.
- AC11: a fix proof with a file that does not load, and one that runs no test.

## Contract

The verdict for a file: passed, or the lines of the spec's proof table.

## Changes

`core/project.py`, the two new `core/` files, `services/red_check.py`, `services/fix_loop.py`,
`services/doctor.py`, `services/setup_files.py`, `project-template/.harness/project.toml`, setup
guide. No new dependency.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
