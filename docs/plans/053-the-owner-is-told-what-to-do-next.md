# Plan 053: The owner is told what to do next, technical design

Technical plan for `specs/053-the-owner-is-told-what-to-do-next.md`.

## How this can fail

**How it can fail**

- A new way to stop is added later without saying what the owner does. Today every stop is a free text,
  written in about 30 places. So the code gets one type for a stop that cannot be made without an
  action, and one place that posts it.
- The message says "Comment `/run-next`" where that does nothing, and the owner goes in a circle. Each
  stop therefore says whether its action carries on by itself, and a test does what each message asks
  and checks that the pipeline then moves or says something else.
- The example answer does not work. Today `/run-next` counts only when it stands alone on the first
  line. "`/run-next` 1 yes, 2 b", which the spec shows as the example, would start nothing.
- The product owner is sent back to the same finding again and again, and each run costs money. It goes
  back once per review; after that the owner decides.
- The owner's `/dismiss` closes a finding that the team should fix. It is opened only for a spec finding
  that the team accepted, tried again and could not close. Every other case keeps the rule of today.

**Simpler ways**

- Change only the texts. Smaller, but the next new stop would bring the same gap back.
- Tell the team in its instructions to number its questions and strike out the answered ones. Smaller,
  but nothing checks it, and the team would have to edit its own old comments by hand. The harness
  writes the questions instead, as it does for findings.

## Promises

1. A stop cannot be made without at least one action for the owner. One place turns it into the message
   that starts "What you do now", with the reason below the actions.
2. Per stop exactly one comment asks the owner for something. The comments that ask today beside it
   (step without a result, round limit, "Loop stopped") lose their request, or become this message.
3. The message is on the PR when there is one, also when a run died, the pipeline is off or the
   feature could not be read. Today those three are on the issue.
4. `/run-next` in the message appears only where the action before it does not carry on by itself.
5. No message names a `harness-` or `uv` command, asks to edit a description or to change a label.
6. A numbered step on the owner's computer posts and prints the same message when the owner has to
   act, with `/vidhi:run <number>` to carry on. When the next step can simply run, it posts nothing.
7. `/run-next` and `/revise-plan` count with an answer on the same line too.
8. The team hands its questions to the harness, which numbers them, refuses one without a recommended
   answer, adds the example and the hidden count, and posts them. A stop with open questions asks for
   the answers with that example.
9. The team names the answered questions; the harness strikes them out where they were asked. The
   others are asked again with the numbers they had, and a new question gets the next free number.
10. A new finding has the letter of its step: `P` plan challenge, `T` tests, `R` review, `S` spec
    review, `D` QA on code. Another letter is refused. `Q` findings that exist stay and all commands
    still work on them.
11. A finding in a message has its id and one line of what is wrong, cut at 150 characters.
12. An accepted spec finding that is not closed goes back to the product owner once per review. After
    that a blocking one stops with what it needs, and `/dismiss` closes it.

## Changes

First PR (AC1 to AC4, AC7 to AC11):

- `core/next_step.py` (new): the actions, the reason, whether they carry on by themselves, and the text
  for GitHub or for the computer.
- `core/pipeline.py`, `services/pipeline_plan.py`, `services/pipeline_run.py`, `services/pipeline.py`:
  each stop names its actions; `RESTART` goes away. `core/bug_triage.py`, `services/gates.py`,
  `services/step_result.py`, `services/owner_commands.py` hand over their reason and post no
  request of their own.
- `services/tell_owner.py` (new) and `cli/step.py`: the message after a step on the computer. Reading the
  next move is split from the label changes that the pipeline makes with it, so a step on the computer
  changes no label.
- `core/commands.py`: the letters, and answers on the same line. `core/ledger.py`: the letter per step,
  and the one new case for `/dismiss`.
- Skills `spec-review`, `spec-answer`, `qa`, `run` and `agents/qa.md`: the new ids; `spec-answer` also
  takes `accepted` findings.

Second PR (AC5, AC6):

- `core/questions.py`, `services/questions.py`, `cli/questions.py` (new): the command `harness-questions`
  with `ask` and `answered`, for the product owner and the engineer in a team run.
- Skills `spec` and `plan` use it in place of writing the comment themselves.

Both: product rows, `docs/system/`, setup guide, CHANGELOG. No new dependency and no new architecture
decision.

## Reading of the spec

- AC3 is about the message at a stop. Two replies are not a stop and keep their words: `/run-next` on an
  issue the pipeline never started says to label it `ready`, because that is how a feature is started,
  and `/run-next` while the pipeline is off names the setting that turns it on.
- AC4 is about the numbered steps. The interviews in the terminal already talk to the owner.

## Tests

- AC1, Promise 1, Promise 2, Promise 3: every stop is caused once, by a list that a test compares with
  the stops in the code; one new comment that asks, on the PR when there is one.
- AC2, Promise 4: the exact text for the spec approval and for two disputed findings; for each stop the
  test does what the message says and the pipeline goes on.
- AC3, Promise 5: all messages of the first test against the forbidden words.
- AC4, Promise 6: a spec step with questions on the computer; a step after which the next can run; a step
  that failed. No label changes.
- AC5, Promise 7, Promise 8: two questions give the exact comment; one without a recommendation is
  refused; "`/run-next` 1 yes, 2 b" carries on and the next step sees the answers.
- AC6, Promise 9: one of two answered; the numbers after a third question.
- AC7, Promise 10: each step with its letter and with a wrong one.
- AC8: `block Q1`, `/dismiss Q1`, `/root Q1 plan` on a PR with an old finding.
- AC9, Promise 11: a finding with a long text of several lines.
- AC10, Promise 12: accepted finding and `/run-next`; a second `/run-next` starts no third try.
- AC11: `/dismiss` before the second try is refused, after it closes the finding and the pipeline goes on.

## Risks

- A PR that is open during the upgrade may have a finding with an old letter on a new round. Old
  findings stay valid, and only new ones need the new letter.
- A comment such as "/run-next is broken" from an approver now starts a run. It costs one run at most.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
