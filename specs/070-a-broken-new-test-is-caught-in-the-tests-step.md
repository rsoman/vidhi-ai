# 070: A broken new test is caught in the tests step

- **Status:** approved (owner); built (issue #295)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #295)
- **Technical plan:** `docs/plans/070-a-broken-new-test-is-caught-in-the-tests-step.md` (written by
  the engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #295 and the owner's answers of 2026-12-29. Adds to spec 002 AC10 and AC11.
  Amends spec 066 AC7.

## Goal

The team finds out that a new test is broken while it is still writing tests, so the owner does not
pay for and start another run for a mistake the team could have fixed at once.

## Words this spec adds

- **Early check:** the engineer's own run, while the tests step is still working, of the check of
  the new tests that the harness runs after the step.
- **Stand-in:** a made-up reply or part that a test puts in place of a real one.

## Out of scope

- A guarantee that the engineer runs the early check. The check after the step stays the guarantee
  (owner's answer 1a).
- Proof by running code that a test could ever pass.
- The test of a bug and the sorting of findings, where tests are also written.
- The lost plan approval after a failed tests step (spec 068).

## Journeys

1. The engineer writes the tests, saves them to the PR and runs the early check. It names a test
   that fails because its stand-in lacks a part. The engineer fixes it in the same run, and the step
   ends well.
2. The team reviews the tests and finds a stand-in that lacks a number the real code reads. No
   correct code could pass that test, so it is put right before the tests are frozen.
3. The early check cannot run a test on this machine. It says why, and the engineer finishes without
   changing a test to get round it.

## Assumptions

- The early check judges committed work only.
- The engineer saves its work to the PR before the first early check, so a run that stops loses
  nothing.
- Files the project tells git to ignore never count as work to commit.
- Each early check takes about as long as the check after the step, so a clean tests step takes
  that much longer.
- The engineer tries at most 3 times in one run.
- The feature needs no new setting, input or access.

## Acceptance criteria

- **AC1** When the engineer runs the early check, it names each new test that fails for a wrong
  reason, already passes or is skipped, with the reason for each. (issue #295, done when 1)
- **AC2** The early check names each criterion that has no scenario and is not marked as not
  testable by a scenario, and each criterion tag that the spec does not have. (owner's answer 2a;
  spec 007 AC9)
- **AC3** For the same committed work, the early check and the check after the step name the same
  problems. (issue #295, what should happen 1)
- **AC4** When the early check finds nothing wrong, it says "Checked <commit>. Every criterion that
  needs a scenario has one tagged, and every new test fails as expected. The test review judges
  whether each test is a good one." (boundary; spec 007 AC11)
- **AC5** Running the early check posts nothing and changes no file. (issue #295)
- **AC6** While a change to the project's files is not committed, the early check runs no test and
  names each such file, to be committed or removed. (boundary)
- **AC7** When something cannot be judged, the early check names every such reason together with
  every problem it could judge. For a time or memory limit reached on one test file it says to see
  whether that test causes it; for every other such reason it says not to change a test. (failure
  case)
- **AC8** The engineer gets the early check on the owner's computer, on GitHub and where the team's
  commands run closed off from the machine, where the harness runs it outside at the team's
  request. (amends spec 066 AC7)
- **AC9** A new test that fails for a wrong reason fails the step after it ends, also when the early
  check was never run. (spec 002 AC10; negative case)
- **AC10** The engineer fixes what the early check names, runs it at most 3 times in one run, and
  when the last one is not clean, says why in a comment on the PR. Not testable by a scenario: it
  depends on what the AI chooses to do. (issue #295, done when 1)
- **AC11** The lead engineer's test review asks of each new test whether correct code would pass it,
  checking each stand-in against the code that reads it, and reports a test that could not pass as a
  blocking finding. Not testable by a scenario: it is a judgement of the AI. (issue #295, done when
  2; adds to spec 002 AC11)
- **AC12** The engineer asks the same question of each new test before finishing the tests step, and
  puts right any test that no correct code could pass. Not testable by a scenario: it is a judgement
  of the AI. (owner's answer 3a)

## Decisions

- Owner's answers of 2026-12-29: (1a) the engineer is told to run the early check, and nothing
  forces it; (2a) the early check also names criteria with no test; (3a) the engineer asks the
  "could correct code pass it" question too, besides the test review.
- A test that could never pass cannot be caught by code alone (issue #295). The question lowers the
  risk and gives no guarantee.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | New tests where one stops on a part its stand-in lacks, one already passes and one is skipped | "To fix:" and one line per test, such as "<file>::<test>: not an expected failure (AttributeError)", "<file>::<test>: already passes; a new test must fail before the code exists" and "<file>::<test>: skipped; a new test must run and fail" |
| AC2 | Leave AC2 of a spec without a scenario, tag a scenario with a number the spec does not have, and mark another criterion as not testable | "To fix:", then "Criteria with no tagged scenario:" with AC2 and "Tags the spec does not have:" with the file, line, scenario and `@AC99`; the marked one is not named |
| AC3 | Run the early check, then let the tests step end with the same committed work | The same problem lines in both |
| AC4 | Run the early check on work with no problem | "Checked <commit>. Every criterion that needs a scenario has one tagged, and every new test fails as expected. The test review judges whether each test is a good one." |
| AC5 | Run the early check on work with a problem | No new comment on the PR, and no file differs from before |
| AC6 | Change one file and add another without committing them | "Commit or remove these first, then check again:" and both files; no test is run |
| AC7 | Make the tests impossible to run and leave a criterion without a scenario; then add a test that never ends | "Not judged:" with the reason and "Do not change a test for this.", then "To fix:" with the criterion; for the endless test, its file and "See whether this test causes it." |
| AC8 | Ask for the early check on the same committed work in each of the three places | The same problem lines in each |
| AC9 | End the tests step with a test that fails for a wrong reason and no early check run | The step fails and the PR shows "Red check failed" with that test |
| AC10 | Read the instructions of the tests step | They say to fix what is named, to run it at most 3 times and to say why in a comment |
| AC11 | Read the instructions of the test review | They hold the question, the stand-in check and that such a test blocks |
| AC12 | Read the instructions of the tests step | They hold the same question and say to put such a test right |
