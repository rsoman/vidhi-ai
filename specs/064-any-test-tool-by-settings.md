# 064: A project can use any test tool by setting it up

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #265)
- **Technical plan:** `docs/plans/064-any-test-tool-by-settings.md` (written by the engineer after the
  ACs are approved)
- **Plan review:** needed
- **Source:** issue #265 and the owner's answers of 2026-12-25. Builds on spec 063.

## Goal

The owner adds a test tool, such as a browser testing tool, by changing the project's settings. The
harness then checks its new tests like any others, with no change to the harness.

## Out of scope

- Ready-made settings for tools other than the Python and TypeScript ones the harness has today and
  one browser testing example. Others are added when a project needs them.
- Report formats other than JUnit XML. A tool that cannot write it needs a converter.
- Judging whether a test is a good one. The harness checks only how it fails.
- Services such as a database (spec 065).

## Journeys

1. **Add a tool.** The owner adds a kind of test to the settings: its folders, the file names that
   are its tests, its command, where its report goes, and what an expected failure looks like.
2. **A change with such tests.** The harness runs the new ones, sees that they fail as expected, and
   carries on.
3. **Nothing to add.** A project that uses the Python and TypeScript tools changes nothing.

## Assumptions

- A kind of test is one entry of the test commands in the project settings (spec 063).
- An expected failure is one that means the code is not there yet or does the wrong thing, not that
  the test or its setup is broken.
- When a file fits two kinds of test, the one listed first in the settings runs it, as today.

## Acceptance criteria

- **AC1** Each kind of test names the file names that are its tests. A changed file in its folders
  whose name matches is one of its tests. (issue #265; owner, 2026-12-25)
- **AC2** A kind of test that names no file names uses the ones the harness uses today
  (`test_*.py`, `*.test.ts`, `*.test.tsx`), and judges failures as today. (issue #265: projects that
  change nothing behave as before)
- **AC3** When a change has no new test that any kind of test recognises, the step fails and the
  message lists the folders and file names looked for. (failure case; spec 002 AC10)
- **AC4** A kind of test can name fixed values that are given to its tests, such as where the tool
  writes its report. They are written out in the settings, never taken from the machine's own
  settings, and on GitHub come from the default branch. A value named like a Claude or GitHub
  sign-in, or like one of the basic settings of spec 063 AC1, is refused before any work, naming it.
  Changes spec 063 AC1 only by adding these values. (issue #265; spec 063 AC1, AC5)
- **AC5** A kind of test lists what marks an expected failure: the kinds of failure and the words a
  failure message starts with. A new test that fails with none of them fails the step, and the
  message names the test, what the tool reported and the marks looked for. (issue #265; owner,
  2026-12-25)
- **AC6** A kind of test says whether a failure that the tool reports as an error, not as a failed
  check, can be an expected one. Unless it says so, an error is never expected. (issue #265:
  browser testing tools report some expected failures as errors)
- **AC7** A report that holds no test never passes, whatever the tool's result. The message names the
  file and says the tool ran no test in it. (failure case; spec 002 AC10)
- **AC8** When a test file's run writes no report that can be read, the step fails and names the
  kind of test, the file and the setting that says where the report goes. (failure case)
- **AC9** The settings file that setup writes shows the Python or TypeScript kind of test filled in,
  and a browser testing example as a comment. The setup guide explains each entry. (spec 003 AC11;
  issue #265)
- **AC10** The health check fails a kind of test that has an empty list of file names or of expected
  failure marks, naming the kind and the setting. (spec 003 AC19; failure case)

## Decisions

- Owner, 2026-12-25: a project sets the file names and the marks of an expected failure; Python and
  TypeScript come filled in; the report stays JUnit XML.
- The fixed values of AC4 were not asked for by name. A browser testing tool takes the place of its
  report from such a value, so without them issue #265 cannot be met.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Add a kind with the names `*.spec.ts`, then add such a test | It is run and judged |
| AC2 | Run a tests step in a project whose settings are unchanged | The same verdicts and messages as before |
| AC3 | Add only a file named `login.check.ts` | `No new tests were found. Looked for test_*.py in tests/.` |
| AC4 | Name a value for the report's place; then name one `GITHUB_TOKEN`; then change a value in a pull request | The report is read. `The test setting "GITHUB_TOKEN" is not allowed: a test is never given a sign-in. Remove it from the project settings.` The default branch's value is used |
| AC5 | Let a new test fail because a file it loads is missing | `tests/test_login.py::test_login: not an expected failure (ModuleNotFoundError). Expected: AssertionError, NotImplementedError, or a message starting "assert " or "expected ".` |
| AC6 | With the browser example, let one test compare 1 with 2 using the other common way, reported as an error; then take that permission away | Expected; then not expected |
| AC7 | Let a test file fail to load so that the tool reports no test | `tests/a.spec.ts: the tool ran no test in this file.` |
| AC8 | Point the report setting at the wrong place | `No report for tests/a.spec.ts (browser tests). Check the report setting of this kind of test.` |
| AC9 | Run the setup command and read the guide | Both are there |
| AC10 | Set the list of file names to empty and run the health check | `The browser tests have an empty list of file names. Name at least one, or remove the line.` |
