# 064: A project can use any test tool by setting it up

- **Status:** approved (owner); built (issue #265)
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
- The other checks a tests step makes. Each criterion still needs its tagged scenario (spec 007).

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
  (`test_*.py`, `*.test.ts`, `*.test.tsx`), and judges failures as today, except as AC3, AC7, AC8
  and AC11 say. (issue #265: projects that change nothing keep working)
- **AC3** A changed file whose name is a test's name but that is in no kind's folders fails the step
  and is named. When a change has no new test at all, the message lists the folders and file names
  looked for. (failure case; spec 002 AC10)
- **AC4** A kind of test can name fixed values that are given to its tests. They are written out in
  the settings, never taken from the machine's own settings. A value can hold the report's place,
  which the harness fills in on each run, for a tool that takes it this way. These names are refused
  before any work, naming the one found: `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`,
  `CLAUDE_CODE_OAUTH_TOKEN`, `GH_TOKEN`, `GITHUB_TOKEN`, `VIDHI_AGENT_TOKEN`, `VIDHI_AGENT_KEY`,
  `PATH`, `HOME` and `USERPROFILE`. Other names, such as a test database's password, are allowed.
  Changes spec 063 AC1 only by adding these values. (issue #265; spec 063 AC1)
- **AC5** A kind of test lists what marks an expected failure: how the reported kind of failure
  starts, and how the failure message starts. A new test whose failure matches none, or that passes
  or is skipped, fails the step, and the message names the test, what the tool reported and the
  marks looked for. (issue #265; owner, 2026-12-25)
- **AC6** A kind of test says whether a failure that the tool reports as an error, not as a failed
  check, can be an expected one. Unless it says so, an error is never expected. An allowed error
  must still match a mark. (issue #265: browser testing tools report some expected failures as
  errors)
- **AC7** A report that holds no test never passes, whatever the tool's result. The message names the
  file and says the tool ran no test in it. (failure case; spec 002 AC10)
- **AC8** When a test file's run writes no report that can be read, the step fails and names the
  kind of test, the file and the setting that says where the report goes. (failure case)
- **AC9** The settings file that setup writes has one filled-in kind of test for Python and one for
  TypeScript, for each of the two that setup finds, and a browser testing example as a comment. When
  it finds neither, it writes the example only. The setup guide explains each entry. (spec 003 AC11;
  issue #265)
- **AC10** The health check fails a kind of test that has an empty list of file names or of expected
  failure marks, naming the kind and the setting. A kind is named by its name, when the settings
  give one, or else by its folder. (spec 003 AC19; failure case)
- **AC11** The proof of a bug fix picks the kind of test by folder and file name. Before the fix, the
  test must fail as an expected failure; after it, the report must hold at least one test and no
  failure. All settings of a kind of test come from the default branch on GitHub. (failure case:
  a file that does not load must not count as proof; spec 063 AC5)

## Decisions

- Owner, 2026-12-25: a project sets the file names and the marks of an expected failure; Python and
  TypeScript come filled in; the report stays JUnit XML.
- The fixed values of AC4 were not asked for by name. A browser testing tool takes the place of its
  report from such a value, so without them issue #265 cannot be met.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Add a kind with the names `*.spec.ts`, then add such a test | It is run and judged |
| AC2 | Run a tests step in a project whose settings are unchanged, with tests that fail as expected | It passes as before |
| AC3 | Add `lib/test_extra.py` outside every folder; then add only a file named `login.check.ts` | `lib/test_extra.py is in no test folder of the project settings.` `No new tests were found. Looked for test_*.py, *.test.ts, *.test.tsx in tests/.` |
| AC4 | Name a value for the report's place; then name one `GITHUB_TOKEN`; then change a value in a pull request | The report is read. `The test setting "GITHUB_TOKEN" is not allowed: a test is never given a sign-in. Remove it from the project settings.` The default branch's value is used |
| AC5 | Let a new test fail because a file it loads is missing | `tests/test_login.py::test_login: not an expected failure (ModuleNotFoundError). Expected: AssertionError, NotImplementedError, or a message starting "assert " or "expected ".` |
| AC6 | With the browser example, let one test compare 1 with 2 using the other common way, reported as an error; then take that permission away | Expected; then not expected |
| AC7 | Let a test file fail to load so that the tool reports no test | `tests/a.spec.ts: the tool ran no test in this file.` |
| AC8 | Point the report setting at the wrong place | `No report for tests/a.spec.ts (browser tests). Check the report setting of this kind of test.` |
| AC9 | Run the setup command and read the guide | Both are there |
| AC10 | Set the list of file names to empty and run the health check | `The browser tests have an empty list of file names. Name at least one, or remove the line.` |
| AC11 | Prove a fix with a test file that does not load before the fix; then with one that runs no test after it | `tests/a.spec.ts failed before the fix, but not in an expected way, so it proves nothing.` `tests/a.spec.ts: the tool ran no test in this file.` |
