# 072: A small fix is checked on its changes only

- **Status:** approved (owner); built (issue #296)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #296)
- **Technical plan:** `docs/plans/072-a-small-fix-is-checked-on-its-changes-only.md` (written by
  the engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #296 and the case of PR #286. Narrows spec 002 AC15 and AC16. Adds to spec 049
  AC2, AC3 and spec 056 AC4.

## Goal

After a small late fix, the owner pays for a look at the fix and what it touches, not for the whole
change to be reviewed and tested again. A missing explanation in the code is caught before it is
pushed, so it needs no run of its own.

## Words this spec adds

- **Blocking finding:** a finding that keeps the PR from being ready, as the review or QA marked it or
  as the owner made it so with the `block` comment.
- **Small fix:** a fix run whose findings were all non-blocking when it started. A fix that answers
  even one blocking finding is not small.
- **Scoped check:** the code review and QA of a small fix. They read the changes the fix made and the
  code those changes affect (what calls them, what they call and the tests of them), and sign off
  again only the criteria that this touches.
- **Full check:** the code review and QA as they are today, over the whole PR.
- **Carried over:** a criterion that QA signed off at an earlier commit of the PR and does not sign
  off again, because the fix did not touch it.
- **Early explanation check:** the engineer's own run, before it saves work to the PR, of the check
  of explanations that the harness runs after the step.

## Out of scope

- Fixes of the plan, the tests or the spec. They keep the checks they have.
- A way for the owner to ask for a full check of a small fix. The label that asks for another review stays as it is.
- Running fewer automated tests. Every test still runs.
- A limit on how large a small fix may be. The size of the fix does not matter, only the findings it
  answers.
- Explanations in files that are not Python. The check names them as not checked, as today.

## Journeys

1. The tester finds one non-blocking fault after the review passed. The engineer fixes it. The code
   review reads the fix and what it touches, and finds nothing. QA runs every automated test, signs
   off the two criteria the fix touches and marks the rest as carried over. The PR is ready with
   two short checks, not two full ones.
2. The reviewer finds one blocking fault. The engineer fixes it. The review and QA that follow are
   full checks, as today.
3. The engineer fixes a fault and, before saving the work, runs the early explanation check. It
   names a new test helper with no explanation. The engineer adds one line and saves once. No
   later run is spent on that line.

## Assumptions

- A finding is blocking or not as the ledger of findings says when the review or QA starts, so an
  owner's `block` comment after the fix counts.
- A fix answers the findings that are waiting for the engineer when its run starts.
- The first review and the first QA of a PR are always full checks.
- Two small fixes in a row are each checked from the commit where the last check ended, so no
  change goes unread.
- The early explanation check judges committed work only, as the early check of spec 070 does, so it
  works the same where the team's commands run closed off from the machine. The engineer commits
  before it and pushes after it.
- The feature needs no new setting, input or access.

## Acceptance criteria

- **AC1** After a small fix, the code review reads only the changes of the fix and the code they
  affect, and says in its report that it was a scoped check, naming the findings and the commits. What is new for the review is the code the changes
  affect and the report line; reading only the newer commits is the rule today.
  (issue #296, what should happen 1; narrows spec 002 AC16)
- **AC2** After a small fix, QA runs every automated test, probes only where the fix changed code,
  signs off each criterion that the changes or the code they affect touch, and marks every other
  criterion as carried over with the commit of its earlier sign-off. (issue #296, what should
  happen 1 and technical notes; narrows spec 002 AC15)
- **AC3** After a fix that answers any blocking finding, also when it answers small ones too, the
  review and QA are full checks, and each report names the finding. When a criterion has no
  passing sign-off from an earlier commit of the PR, QA is a full check and names that criterion.
  (issue #296, not included; edge case)
- **AC4** A problem found by a scoped check in the changed lines or the code they affect is a
  finding as usual, and the PR is not ready until it is fixed or put off by the owner. A problem
  elsewhere in the PR is raised only when it is a real bug or a security hole. (spec 002 AC16;
  spec 055 AC1, AC4, AC5)
- **AC5** Two small fixes in a row: the scoped check of the second reads everything changed since
  the commit where the check of the first ended. (boundary)
- **AC6** When a scoped check sees that the fix reaches beyond what its findings name, the reader
  widens it to a full check and says so in the report. Not testable by a scenario: it is a
  judgement of the AI. (issue #296, not included)
- **AC7** Before saving work to the PR, the engineer can run the early explanation check. It names
  each new or changed Python function, method and class with no explanation, and each file it could
  not read. (issue #296, what should happen 2; spec 049 AC2, AC3)
- **AC8** For the same files, the early explanation check and the check after the push name the same
  places. (issue #296, done when 2)
- **AC9** The early explanation check posts nothing and changes no file. When it cannot read a changed file,
  it says which and why, and the engineer goes on. When it finds nothing, it
  says "Every Python function, method and class in the changed files has an explanation."
  (spec 049 AC2; boundary)
- **AC10** The check after the push stays: code with no explanation still stops the review and
  sends the engineer back once, also when the early explanation check was never run. (spec 056 AC4;
  negative case)
- **AC11** The engineer gets the early explanation check on the owner's computer, on GitHub and
  where the team's commands run closed off from the machine, as spec 070 AC8 does for its early
  check. (spec 066 AC7)
- **AC12** The engineer runs the early explanation check before each push of the build and fix
  steps and adds what it names. Not testable by a scenario: it depends on what the AI chooses to
  do. (issue #296, what should happen 2)
- **AC13** While a change to the project's files is not committed, the early explanation check
  reads nothing and names each such file, to be committed or removed. (spec 070 AC6; boundary)

## Decisions

- The early explanation check shows the first 200 places and says how many more there are, as the
  comment after the push does, so the two always read alike.
- The spec stays whole at 13 criteria: both halves are the two "done when" lines of issue #296, and
  the owner chose one PR per ticket (2026-12-29) and one PR for spec, plan and code (2026-12-30).
- A small fix is decided by the findings it answers, not by its size. The issue says "a fix for a
  minor fault"; the ledger of findings is the one record that tells a minor fault from a blocking
  one. The owner confirms this at the AC gate.
- Spec 002 AC16 already says that re-reviews and re-tests look only at what changed. This spec adds
  what that did not say: QA does not sign off every criterion again, and the report says which kind
  of check ran and why.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Fix one non-blocking finding, such as R2, then let the review run | The review report starts "Scoped check of the fix for R2, commits <from> to <to>." and its findings name only the changed lines and what uses them |
| AC2 | Fix one non-blocking finding that touches code for AC1 only, then let QA run | The QA report shows every test run, a sign-off for AC1 and "Carried over from <commit>" for each other criterion |
| AC3 | Fix a blocking finding; then fix a small one on a PR where QA never signed off AC3 | "Full check: R4 is blocking." and "Full check: AC3 has no earlier sign-off." |
| AC4 | Make the fix add a fault in the lines it changes and leave another fault in a file it did not touch | The first is a finding that keeps the PR from being ready; the second is not raised unless it is a real bug or a security hole |
| AC5 | Make two small fixes in a row | The second report names the commits from the end of the first check to the new head |
| AC6 | Read the instructions of the review and QA | They say to widen to a full check, and to say so, when the fix reaches beyond its findings |
| AC7 | Change a file with a new function with no explanation and a file in another language, then run the early explanation check | "No explanation: `name` in <file>, line <n>. Add one line that says what it does." and "Not checked: <file> (only Python is checked)." |
| AC8 | Run the early explanation check, save the same work and let the harness check it after the push | The same lines in both |
| AC9 | Run it on work with a missing explanation, on a file Python cannot read, then on work with none | No new comment on the PR and no changed file; "Not checked: <file> (Python cannot read it)."; for clean work, "Every Python function, method and class in the changed files has an explanation." |
| AC10 | End a fix with a function with no explanation and no early check run | The harness names it on the PR, the review waits and the engineer is sent back once |
| AC11 | Run the early explanation check in each of the three places | The same lines in each |
| AC12 | Read the instructions of the build and fix steps | They say to run the early explanation check before each push and to add what it names |
| AC13 | Change one file and add another without committing them, then run the early explanation check | "Commit or remove these first, then check again:" and both files; nothing is read |
