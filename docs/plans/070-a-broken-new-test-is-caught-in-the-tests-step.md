# Plan 070: A broken new test is caught in the tests step, technical design

Technical plan for `specs/070-a-broken-new-test-is-caught-in-the-tests-step.md` (issue #295). An
independent Claude session challenged the draft three times before the spec was written.

## The problem

Before any code, the engineer writes tests that must fail for the right reason. Two kinds of broken
test got through on PR #286.

1. **Wrong reason, seen too late.** Two new tests failed with `AttributeError` because a stand-in
   for GitHub lacked a part. The harness judges this only after Claude has exited. The step ended
   as an error, and you had to send `/run-next`.
2. **Could never pass.** A test posted a stand-in review comment without the non-blocking count the
   harness reads. It failed, which looks right before code exists, so both test reviews passed it.
   The engineer found it while building, and you had to send `/allow-test-change`.

What the first one cost, from the run records on PR #286: the failed run was 31 minutes and $2.41,
but its commits were kept. The repeat run was 6 minutes and $0.94. So the avoidable part is about
$0.94, 6 minutes, one command from you, and the lost plan approval that followed (#287). The issue
says the first run was thrown away, which overstates it.

## How it works

Two changes, one for each kind of broken test.

**Wrong reason: the engineer runs the harness's own check while still working.** A new command,
`harness-new-tests check <pr>` (called like every harness program, as `uvx --from
"${CLAUDE_PLUGIN_ROOT}" harness-new-tests check <pr>`), runs what the harness runs at the end of the
step: every criterion has a scenario, and every new test fails for an expected reason. It prints the
verdict and posts nothing. The tests step keeps today's order, commit and push first, so no work is
lost if the run stops. Then it checks, fixes, commits, pushes and checks again.

```mermaid
flowchart TD
  A[Engineer writes scenarios, tests, stubs] --> B[Commit and push]
  B --> C[harness-new-tests check]
  C -- something to fix --> D[Fix it] --> B
  C -- only not-judged left --> S[Say why and finish]
  C -- clean --> F[Finish]
  F --> E[Harness runs the same check, as today]
  S --> E
```

The command is the **early check** of spec 070. It sorts what it finds into two lists. **To fix:** a bad test, a missing scenario, a tag
the spec does not have. **Not judged:** no containers, a failed install, any time or memory limit, unreadable
settings, no test report. The engineer fixes everything in the first list, also when the second is not empty. A line in
the second says not to change a test, except a limit reached on one test file, where it says to see
whether that test causes it. Work not committed is handled first: no test runs, and the files are
named.

**Could never pass: a question for the reader of the tests.** The test review, and the engineer
before finishing, ask of each new test: would code that meets the criterion pass it? For each
stand-in (fake reply, stub, fixture) they open the real code that reads it and check that every
field it needs is there.

## Approaches

### A. How the engineer hears about a wrong reason

| Approach | What you get | What it costs | How it fails |
|---|---|---|---|
| A1. Better words in the tests step only | No code | Nothing | The step already says tests "must fail by assertion or `NotImplementedError`". PR #286 shows that is not enough: the engineer does not apply the harness's exact rule |
| **A2. A command that runs the same check, and the step says to use it** (recommended) | One verdict for both runs, fixes happen with the files already in Claude's context. A small new command, one change to the check's result, and skill text | 1 to 2 minutes each time it runs (inferred from PR #286: 97 and 62 seconds from Claude's end to the run record, which includes this check) | Claude skips the command. The end check still catches it, so the worst case is today. The issue's first "Done when" is then not guaranteed |
| A3. A Stop hook runs the check when Claude tries to finish and sends it back ([exit code 2 keeps Claude going](https://code.claude.com/docs/en/hooks)) | Cannot be skipped by Claude, same run | A new hook that fires in every session, a way to tell which step is running, and a long hook timeout. Where the team's commands run in a container it has no Docker and must go through the harness | A check that cannot pass keeps Claude going until the turn or time limit. Whether it fires in `claude -p` at the turn limit is not verified |
| A4. The harness resumes the same Claude session with the problems after its own check fails | Cannot be skipped, no new command for Claude | Two Claude processes in one run: cost, turns, transcript, time limit and the guard check all need to handle both. `run_step.py` is at 296 of 300 lines | A resumed run that fails leaves a half-counted record |
| A5. After its own check fails, the harness sends the engineer back once in a new run, as it already does for code with no explanation (spec 056 AC4) | Cannot be skipped, no new command, known pattern | A second run each time it happens (on PR #286: 6 minutes and $0.94). You send no command | The fixes happen after the run, so it does not meet "within the same run" |

### B. How a test that could never pass is found

| Approach | What you get | What it costs | How it fails |
|---|---|---|---|
| B1. The question in the test review only (what the issue asks) | One skill line | A finding costs a triage run and a second review | The reviewer misses it, as two did |
| **B2. The same question also in the tests step** (recommended) | Caught while writing, when it is free to fix | A few more file reads per run (not measured) | The writer is the worst judge of its own stand-in |
| B3. Write throwaway code until the tests pass, then delete it | Real proof | Close to the cost of the implement step, and tests may be bent to fit that code | The throwaway code leaks into the build |

## The choice

A2 and B2. A2 is what the issue asks ("the AI runs the same failure check during the step"), and
the end check stays as the guarantee. What is given up:

- Nothing forces Claude to run the command, so "a wrong reason is reported within the same run" is
  an instruction, not a guarantee. If a later run shows it skipped, add A5 or A4.
- A clean run costs 1 to 2 minutes more, because the check runs twice. Each fix adds another.
- B2 lowers the chance of a test that could never pass. It does not remove it.

## Design

Each part has one job.

- **The verdict** (`services/new_tests.py`): `judge_new_tests` gives the coverage result and the red
  result for a PR's checkout. `check_new_tests` (end of step, posts comments, fails the step) and
  the new command (prints, posts nothing) both use it, so they cannot drift (AC3). Today the end
  check stops at a coverage gap and never posts the red lines. It now posts the red lines
  too, under their own heading.
- **Judged bad or not judged** (`services/red_check.py`): `RedResult.problems` stays every line, so
  the red check's own verdict is unchanged. A new `not_judged` holds the lines of that list that could not be
  judged, each with whether one test file's limit caused it. `services/test_runner.py` records that
  on the run, because only it knows which limit ended the run.
- **The command** (`cli/new_tests.py`): 0 clean; 1 only things to fix; 2 something was not judged,
  also a base commit that is missing or a PR that could not be read, with the things to fix still
  listed.
- **Only committed work is judged.** One function lists what is not committed, untracked files
  included, ignored files and `.harness/` left out (the harness swaps that folder for the default
  branch's). The command checks it on a direct run. In a container the stand-in that sends the
  commits checks it, because the harness's own copy never holds uncommitted files.
- **Where it runs (AC8).** On the owner's computer and on GitHub without a container, Claude runs
  beside the harness and the command runs the tests itself, as `harness-ledger check` does. Where
  the team's commands run in a container, the command is listed with those the harness runs outside
  for it (`core/box_commands.py`), with its commits sent along. The `check` word is there because
  that list is keyed by sub-command.
- **The question** lives in the two skills. A "no" from the reviewer is a blocking finding that
  cites the criterion (AC11).

Extending it: the bug test and triage steps can call the same command later with a flag for "new
tests only", with no change to the verdict.

## What could break it

| Change or event | What would break | How likely, known from | Answer |
|---|---|---|---|
| The engineer makes a test "fail right" by wrapping it in an assert | The check passes a test that proves less | Possible | The test review reads every test; B2 asks it again |
| The check cannot run (no containers, install fails, time limit) | Claude edits tests to get round it | Possible | These are "not judged", and the step says never to change a test for them. A test that hangs also lands here and is not fixed by this rule, because the whole check's time limit names whichever file came next. The message for one file's limit says to look at that test. 3 tries at most |
| Reruns push the step past its 45 minute limit | Run stopped, as today's failure | Low: the PR #286 run was 32 minutes and one check about 2 | Accepted |
| Slow test suites in another project | Each rerun costs up to 25 minutes | Likely for a large project | Accepted for now. Only the changed test files run |
| PR 304 (#287) edits `skills/tests/SKILL.md` and the list of outside commands | A merge conflict | Certain, both change those lines; it does not touch `services/new_tests.py` | Whichever merges second keeps both changes |
| A later change to how commands leave the container | The command is refused inside it | Possible | A test lists the command with the other outside commands |

## Tests

Scenarios in `tests/features/early_check.feature`, tagged `@spec-070`, run the command on a real
repository with a pytest runner and a fake GitHub.

| AC | Test |
|---|---|
| AC1 | A test that stops on a missing part, one that passes and one that is skipped are each named with the reason; exit 1 |
| AC2 | A criterion with no scenario and a tag the spec does not have are named, the not testable one is not |
| AC3 | The command and the end of step check give the same problem lines for one commit |
| AC4 | Clean work gives the exact sentence with the commit; exit 0 |
| AC5 | No new comment on the fake GitHub, and the working folder is unchanged |
| AC6 | A changed tracked file and a new file are named, no test runs, exit 1; an ignored file and `.harness/` are not named; the container's stand-in refuses the same way and sends nothing |
| AC7 | No report and a missing scenario give both lists and exit 2; a test that never ends names its file and says to see whether it causes it; the whole check's limit, a failed install, unreadable settings and a missing base commit say not to change a test |
| AC8 | The command is accepted by the list of outside commands, sends commits, and run through the harness gives the same lines |
| AC9 | The end of step check still fails with "Red check failed" when the command was never run |
| AC10, AC11, AC12 | Not testable by a scenario. Plain tests check that the two skills hold the instructions |

## Contract

    harness-new-tests check <pr>

    exit 0
    Checked <commit>. Every criterion that needs a scenario has one tagged, and every new test
    fails as expected. The test review judges whether each test is a good one.

    exit 1, work not committed (no commit is judged)
    Commit or remove these first, then check again:
    - <path>

    exit 1
    Checked <commit>.

    To fix:
    - <file>::<test>: <reason>
    <the coverage message, when a criterion or tag is wrong>

    exit 2
    Checked <commit>.

    Not judged:
    - the base commit <commit> is not in this clone. Do not change a test for this.
    - <reason> Do not change a test for this.
    - <file>: <limit> See whether this test causes it.

    To fix:
    ...

No new setting, workflow, label or comment.

## Changes

One PR.

| Part | Change |
|---|---|
| `services/new_tests.py` | One verdict function, used by the end check and the command |
| `services/red_check.py`, `services/test_runner.py`, `core/test_runs.py` | Keep "not judged" apart from "judged bad" |
| `cli/new_tests.py`, `pyproject.toml` | The command |
| `adapters/git.py`, `cli/box_client.py` | Name the work not committed |
| `core/box_commands.py` | List the command as run outside, with commits |
| `skills/tests/SKILL.md`, `skills/review-tests/SKILL.md` | The instructions above |
| `docs/product/build.md`, `docs/system/architecture.md`, `docs/system/technical-design.md`, `CHANGELOG.md` | What is true afterwards |

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.

## Not in this plan

The bug test and triage steps, the lost approval (#287), a cheaper re-check after a small fix
(#296).
