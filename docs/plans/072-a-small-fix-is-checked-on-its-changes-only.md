# Plan 072: A small fix is checked on its changes only, technical design

Technical plan for `specs/072-a-small-fix-is-checked-on-its-changes-only.md` (issue #296). The spec
says what and why; this plan says how.

## The problem

After review has passed, QA finds one small fault. The engineer fixes it. Today the pipeline then
runs the code review and QA again as if the PR were new. On PR #286 that was two fix runs, one more
code review and one more test pass: about $1.98 and 29 minutes of AI time for a few changed lines
(from the issue, not re-measured here). Two things add to it:

1. **Nothing tells the reviewer or QA that this is only a small fix.** The review skill already
   says "round 2: only the commits since the previous review", but QA signs off every criterion
   again, and neither says which kind of check it did.
2. **A missing one-line explanation costs a whole run.** The harness names code with no explanation
   only after the push. It sends the engineer back once, which is a new run for one line.

## How it works

Two separate changes. They share nothing but the issue.

### One: the harness decides the size of the check, the AI does it

The decision is plain facts, so the harness makes it, before the review or QA starts, and tells the
AI in its prompt. The AI is never asked to guess whether the fix was small.

```mermaid
flowchart TD
  F[Fix step ends ok] --> R[Run record notes the findings it answered, answered=R2,D1]
  R --> N[Review or QA is about to start]
  N --> Q{Latest ok build or fix run is a fix,<br/>all its findings still non-blocking,<br/>this step ran ok before, at another commit?}
  Q -- yes --> S[Prompt: scoped check, from commit, to commit, the line to start the report with]
  Q -- no --> U[Prompt: full check and why, or nothing when it is the first one]
  S --> A[Review reads the fix and what it touches.<br/>QA runs every test, signs off touched criteria, carries over the rest]
  U --> B[As today]
```

What the harness reads, all of it already on the PR:

- **Which run came last.** The run records say which of build (`implement`) or `fix` ended ok most
  recently. Anything but a fix means a normal first check.
- **What the fix answered.** New: the fix's run record gets `answered=R2,D1`, the findings that
  were waiting for the engineer when it started (accepted or upheld, not plan findings), the same
  set the pipeline sends to `fix` today.
- **Every fix since the last check.** The answered findings of all fix runs since the latest ok run
  of this step are joined, also those of a fix run that ended in an error. One blocking finding
  among them, or none answered at all, makes the check full. A fix that failed and was retried
  therefore cannot hide a blocking fix behind a later small one.
- **Whether any is blocking.** Read from the findings record when the review or QA starts, so the
  owner's `block` comment after the fix counts (spec assumption).
- **Where the last check ended.** The head commit of the latest ok run of the same step. That is the
  `from` commit of the report line, and for QA the commit its carried-over criteria cite. Two small
  fixes in a row therefore each read from where the previous check ended (AC5). If that head is
  the head now (a re-review the owner asked for with nothing new), the check is full.
- **No earlier run of the step** means full, with the reason "QA has not signed off this PR before"
  (or the review equivalent).

The prompt gets a short notice after `/vidhi:review <pr>` or `/vidhi:qa <pr>`, in the same way the
owner's `/fix` words already reach the fix step. It holds the exact first line the report starts
with (AC1, AC2, AC3), the commits, and the rule for that kind of check. The review and QA skills
say what to do with each kind. Nothing about the pipeline's order of steps changes.

### Two: the engineer can ask the same question as the harness, before pushing

A new command, `harness-explanations check <pr>`, runs what the harness runs after a push: the same
function over the same files, committed work only (the way `harness-new-tests check` works, and for
the same reason: where the team's commands run in a container, the harness runs it outside with the
commits sent along). It prints, posts nothing and changes nothing. The build and fix skills say:
commit, run it, add what it names, commit, then push.

```mermaid
flowchart LR
  A[Engineer commits] --> B[harness-explanations check]
  B -- names a place --> C[Add one line, commit] --> B
  B -- clean --> D[Push]
  D --> E[Harness checks again after the push, as today]
```

## Approaches

### A0. Why a record field and not the findings record

The findings record also moves, as statuses and a history, but it does not say which fix run
moved a finding, and a fix by hand moves it the same way. The run record says exactly which run
had which findings waiting, so the field stays. The cost is that records written before the
upgrade have none, which gives a full check, as today.

### A. Who decides small or scoped

| Approach | What you get | What it costs | How it fails |
|---|---|---|---|
| A1. Words in the skills only: "if the last fix was small, read less" | No code | Nothing | The AI has to work out from the PR whether the fix was small, and it does not agree with itself between runs. No test can prove it |
| **A2. The harness decides from the run records and the findings record, and puts it in the prompt** (recommended) | One answer, testable with a fake PR | A new field in the fix record, one pure function, a prompt notice | The facts are wrong when records are missing: then the check is full, which is today's behaviour |
| A3. The pipeline skips or shortens the steps itself | Cheapest runs | Changes the order the pipeline works out and every stop and status text that depends on it | A skipped step leaves no sign-off for the merge gate |

### B. How the early explanation check gets its files

| Approach | What you get | What it costs | How it fails |
|---|---|---|---|
| B1. Read the engineer's files on disk, committed or not | Works before any commit | In a container the harness's copy never holds uncommitted files, so it cannot work there | The three places give different answers |
| **B2. Committed work only, like the early check of the tests** (recommended) | One answer in all three places, and the same function as the check after the push | The engineer commits first. The fix skill already says to commit before the push | Uncommitted work is not judged: it is named, and nothing is read |

## The choice

A2 and B2. The harness knows facts the AI cannot reliably gather; the AI does the reading. What is
given up:

- **The AI can still read too much or too little.** The notice is an instruction. A scoped review
  that misses a problem in the code a fix affects is the real risk of this issue, and it is the
  price of the saving. AC6 lets the reader widen the check, and the first full check of the PR
  stays.
- **Nothing forces the report line.** The harness does not check the report starts with it. If a
  later run shows reports without it, add that check after the step.
- **A carried-over criterion rests on the earlier report.** The harness cannot read QA's free-form
  table. The prompt tells QA to carry over only rows that said pass and to check any other
  criterion in full and name it. When QA has never signed off, the harness says so itself, so the
  literal "names that criterion" of AC3 is for the second case only.
- **The saving is not measured.** The issue's figures are from one PR. The next retrospective
  should compare the cost of a fix round before and after.

## Design

Each part has one job.

- `core/check_scope.py` (pure): `answered_by(findings)` gives the ids a fix will answer.
  `scope_of(step, records, findings, head)` gives a `Scope`: scoped or full, the report's first
  line, the commits. `scope_notice(step, scope)` writes the prompt text. No GitHub, no files.
- `services/check_scope.py`: reads the run records and findings record of a PR and returns the
  notice for a step, empty for any step but review and QA. `fix_loop.step_prompt` adds it.
- `core/run_record.py`: `format_record` writes `answered=` when given. `run_step` gives it for the
  fix step from the findings the step started with (`Before.findings`).
- `services/explanations.py`: today `report_pushed` finds the changed Python files, reads them and
  posts. Its finding part moves into `unexplained_in_checkout`, which the post and the new command
  both call. That is why the two cannot drift (AC8).
- `cli/explanations.py`: `harness-explanations check <pr>`. Uncommitted files stop it first
  (the wording of `core/new_tests_report.not_committed`, AC13), then the verdict, exit 0 clean, 1 named
  places, 2 could not be judged.
- `core/box_commands.py`: the command is run outside the container, with commits sent (AC11).

Extending it: a third kind of check (for example "docs only") would be one more case in
`scope_of` and one more notice, with no change to the pipeline or the skills' shape.

## What could break it

| Change or event | What would break | How likely, known from | Answer |
|---|---|---|---|
| The review marks a finding blocking after the fix started | The notice says scoped for a blocking fix | Possible: the owner's `block` | The check reads the findings record when the check starts, not the fix's |
| A fix by hand, with no fix run | No `answered` field | Likely | The latest ok run is then not a fix: full check, as today |
| An old fix record without the field | Same | Certain for open PRs after upgrade | Full check, as today |
| Reviews posted by another reviewer than the step (GitHub's automatic review, `review.yml`) | They do not read the notice | Possible | They are the same step run by the harness; a hand review is not scoped |
| The `.harness` list of outside commands changes | The new command is refused in a container | Possible | A test lists it with the other outside commands |
| PRs for #292 and #293 edit the same skills | Merge conflicts in the skill files | Likely | Whichever merges second keeps both. Main is merged in before the PR is opened for review |

## Promises

1. After a fix whose findings are all non-blocking, the prompt of the review and of QA holds a
   scoped notice with the findings, the commits and the report's first line.
2. In every other case the prompt holds a full-check notice with the reason, or nothing for the
   first check of a PR.
3. The fix's run record names the findings the fix answered.
4. `harness-explanations check` names the same places as the check after the push, posts nothing,
   changes no file and refuses uncommitted work.
5. The check after the push still stops the review when a place has no explanation.

## Tests

Scenarios in `tests/features/small_fix_check.feature`, tagged `@spec-072`, on in-memory GitHub
fakes and real git for the new command.

| AC | Test |
|---|---|
| AC1 | A fix record with `answered=R2` and R2 non-blocking: the review's prompt holds "Scoped check of the fix for R2, commits <from> to <to>." and the rule to read the changes and what they touch |
| AC2 | The same for QA: prompt says to run every automated test, sign off touched criteria and carry the rest over with the `from` commit |
| AC3 | An answered finding that is blocking, or a blocking one among small ones, gives "Full check: R4 is blocking."; QA with no earlier run gives "Full check: QA has not signed off this PR before." |
| AC4 | Plain tests that the skills tell the reader to raise a problem in the changed lines as a finding, and elsewhere only a real bug or a security hole |
| AC5 | Two fix records in a row: the second notice starts at the head of the first check. A first check that ended in an error has no ok head, so the second is full. A re-review at the same head is full. A blocking fix followed by a failed run and a small fix is full |
| AC6 | Not testable by a scenario. Plain tests check that the skills hold the instruction to widen |
| AC7 | A new function with no explanation and a file in another language: both lines of the contract below |
| AC8 | The command, the check the harness posts after the push and the gate before the review (which reads the PR through GitHub) give the same lines for one commit |
| AC9 | No comment on the fake PR, no file changed; a file Python cannot read gives "Not checked: ... (Python cannot read it)."; clean work gives the sentence; a base commit missing from the clone gives exit 2 with the reason |
| AC10 | With the command never run, the existing gate still sends the engineer back |
| AC11 | The command is on the list of outside commands, needs commits, and runs through the harness stand-in with the same lines |
| AC12 | Not testable by a scenario. Plain tests check that the build and fix skills hold the instruction |
| AC13 | A changed tracked file and a new file are named, nothing is read, exit 1 |
| Promise 3 | The fix step's record holds `answered=` with the waiting findings only, plan findings left out |

## Contract

    harness-explanations check <pr>

    exit 0
    Every Python function, method and class in the changed files has an explanation.
    Not checked: <file> (only Python is checked).

    exit 1, work not committed
    Commit or remove these first, then check again:
    - <path>

    exit 1
    No explanation: `name` in <file>, line <n>. Add one line that says what it does.

    exit 2
    The explanations could not be checked: <reason>

Prompt notice for review and QA (new text after the skill name and the PR number):

    Check scope: scoped. Start with this line: Scoped check of the fix for R2, R3, commits <from> to <to>. ...
    Check scope: full. Start with this line: Full check: R4 is blocking.

Run record field: `answered=R2,D1`, on the fix step's records only.

## Changes

One PR with the spec and the plan.

| Part | Change |
|---|---|
| `core/check_scope.py`, `services/check_scope.py` | The decision and the notice |
| `core/run_record.py`, `services/run_step.py`, `services/fix_loop.py` | The record field and the prompt notice. `run_record.py` (296 lines) and `run_step.py` (295) are near the 300 line limit, so `format_record` gets one general `extra` list of marker fields, and the field's own text is written in `core/check_scope.py`. The notice is added in `step_prompt` next to the owner's `/fix` words; the walkthrough and update steps get none |
| `services/explanations.py`, `cli/explanations.py`, `pyproject.toml`, `core/box_commands.py` | The early explanation check |
| `skills/review/SKILL.md`, `skills/qa/SKILL.md` | What to do with each notice |
| `skills/implement/SKILL.md`, `skills/fix/SKILL.md` | Run the early explanation check before the push |
| `docs/product/`, `docs/system/architecture.md`, `docs/system/technical-design.md`, `CHANGELOG.md` | What is true afterwards |

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.

## Not in this plan

A way for the owner to force a full check, a size limit for a small fix, and a check that the
report starts with the notice's line.
