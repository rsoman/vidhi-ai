# Plan 076: Choices show what they cost, and a changed choice reaches the spec, technical design

Technical plan for `specs/076-a-changed-choice-reaches-the-spec.md`.

## The problem

The plan step asks the owner to pick between designs in one line, so the owner picks without seeing
what each one costs. And when the owner changes their mind, the plan step may change only the plan,
so the spec says one thing and the plan another until someone edits it by hand.

## How it works

```mermaid
flowchart TD
  P[Plan step asks a choice with four points per option] --> H[Harness keeps it back and says so]
  H --> C[New step choice-challenge: lead engineer judges each option]
  C -->|unfinished| T[The PR says: comment /run-next to try again]
  T -->|/revise-plan| P
  C -->|finished| Q[Harness asks the numbered question, with the points and the view]
  Q --> A[Owner answers, or comments /revise-plan]
  A --> R[Plan step: may also change specs and product pages]
  R --> S{Criteria affected?}
  S -->|none| N[Plan approval as today]
  S -->|AC3| V[Spec changed, approve the spec, then the plan]
  S -->|not possible| X[Nothing changed, the PR says what it needs]
```

**Part one, the choice.**

1. The engineer asks as today. A choice also carries `options`, each with `get`, `adds`, `risk` and
   `wrong`. The ask is refused when a point is missing, or when the recommended answer is a single
   letter and there are no options.
2. The harness does not post a choice as a question yet. It keeps it in a hidden line of a comment
   that says the options are being challenged. The plan run then ends well without the plan checks,
   the PR gets no "needs you" label, and `choice-challenge` starts next. A waiting `/revise-plan`
   stays waiting, and the plan does not count as finished. Such a run still may change only what it
   is allowed to, and does not finish if it changed any criterion.
3. While a choice is kept back, the only step that can run is `choice-challenge`. The lead engineer
   writes a heading for each option and says whether its four points hold and what is missing.
4. When every heading has an answer, the harness posts the numbered question with the points and
   the lead engineer's view under it.

**Part two, the changed choice.**

5. A plan run that starts with a `/revise-plan` waiting, or with an approver's answer to read, may
   also write `specs/` and `docs/product/`. The harness decides this when the run starts and notes it
   in a hidden line with the starting commit. Checks and retries read that line, so striking out the
   answered question during the run takes nothing away.
6. It ends with a comment `### Criteria affected` that says `none`, a list such as `AC3, AC5`, or
   `not possible:` and what it needs.
7. The harness compares the criteria before and after the run. What the comment names and what
   changed must be the same. `none` allows no spec change, `not possible` allows no change at all.
8. When criteria changed, the spec approval stops counting (it does today), and the harness now
   also stops the earlier plan approval from counting. It records this however the run ended, by
   comparing with the noted starting commit. An approver's answer also owes a plan run, so the
   pipeline cannot go straight to "the plan is ready" after it.

## Approaches

**Who challenges a choice.**

**A. A new step, `choice-challenge` (chosen).**
- For: it works like every other step: by hand, in the pipeline, with its own model and limit.
  Nothing that reads plan challenges changes.
- Against: a new name to wire in about ten places.

**B. Let `plan-challenge` do it.**
- For: no new step.
- Against: a finished plan challenge means "the lead engineer read this plan". A run that only read
  options must not count, in the approval, the round limit or the findings. Every one of those
  places would need "except when it was about choices". Missing one lets an unread plan be approved.

**C. The engineer starts a reviewer inside the plan run.**
- For: no wiring.
- Against: not independent, and the harness cannot check that it happened.

**How the harness knows which criteria changed.** It compares the spec text before and after the
run (chosen), with the same function that writes "AC3 changed" today. The other way, trusting the
list in the comment, would let a criterion change without you being told.

## The choice

A, plus the comparison. It costs one more step name and one extra team run for each set of choices,
which the spec accepts. Given up: until a cut-off spec change is finished, the plan step runs on a
spec you have not approved again. You are asked to approve it as soon as a run finishes.

## Design

**Choices.** `core/questions.py` gets the optional `options` on a question and its checks.
`core/choices.py` (new) holds the kept-back form, its hidden line and the text shown to you.
`services/choices.py` (new) keeps it back, checks the headings and posts the question. One part
writes what you see, so the four points look the same here and in the question on a part of a plan.

**The new step.** `choice-challenge`, role lead engineer, writes no file. It may start only while a
choice is kept back. The pipeline picks it before any other planning move, also when the spec needs
no plan review and also when there is no plan yet. It has no findings and no round limit of its
own: the engineer is not asked to redo a choice, you decide with the view in front of you. A change
you want in the options is a normal comment to the plan step.

**Unfinished challenge.** The choice stays kept back, the PR says "The options were not
challenged. Comment `/run-next` to try again.", and the pipeline stops there. If it keeps failing
you have a way out: `/revise-plan`, or `/run-next` with words after it, throws the kept choice away
and runs the plan step with what you wrote. A bare `/run-next` tries the challenge again.

**Spec changes.** `services/part_plan.py` already opens `specs/` and `docs/product/` to a plan run
that drops a part. It gets two more reasons to do so: a waiting `/revise-plan`, and an approver's
comment that answers an open question. The engineer cannot open the folders itself. While such a
change is unfinished, the plan step passes the spec gates and the pipeline skips its own "approve
the spec" stops, as for a drop. Only a finished plan run ends that, so you are never asked to
approve a half-made change.

**When criteria changed.** A change to criteria must come with a change to a product page, or the
step does not finish. Whether the proof table was updated is left to you and QA. A drop and a
redesign answer need the `Criteria affected` statement too, so the drop tests of spec 075 gain that
heading. A "not possible" run gets its own reply, not "the plan answers your `/revise-plan`".

**Plan approval.** A hidden line is posted when criteria changed. Plan approvals older than that
line do not count, saved approval records included, also when the plan text did not change. An
`/approve-plan` written before the new spec approval does not count. An open or kept-back choice
blocks the plan approval and the tests. The message "The approved plan stays." is then not used.

**Plan approaches (AC4).** Only the two skills and the plan template change: each approach shows the
four points, and the plan challenge says which are missing. The harness does not check the words,
so old plans keep working.

**Jobs and repetition.** Deciding what may be written, and checking what was written, stay in one
module. The four point names are defined once. A further kind of choice is one more caller of the
same ask.

## Promises

1. A question with options lacking any of the four points, or a recommendation among them, is
   refused and names the option and the point.
2. A question recommending a letter (`b`, `b)`, `option b`) without options is refused.
3. A choice is not numbered or posted as a question until the challenge finished with a view on
   every option.
4. While a choice is kept back, `choice-challenge` is the step that runs, by hand and in the
   pipeline; the plan, tests and plan challenge wait.
5. An unfinished challenge posts the retry message and no question.
6. A choice-challenge run changes no file, adds no finding and does not count as reading the plan.
7. Only a plan run with a reason (a revision, an answer, a drop) may write specs and product pages.
8. Such a run without a `Criteria affected` statement does not finish.
9. The named criteria and the changed criteria must be the same.
10. "none" with a spec change, and "not possible" with any change, do not finish.
11. After criteria changed, no earlier plan approval counts.
12. A PR with no choice and no revision behaves as today.
13. A cut-off spec change can be run again, is compared with where it started, and lapses the plan
    approval even when it never finished.
14. An approver can always replace a kept-back choice with a new plan run.
15. An answered plan question leads to a plan run.
16. A run that asks a choice and also changed a criterion or a file it may not write does not
    finish.

## What could break it

- A choice written as a plain question, with the options in the text and `yes` as the answer. The
  harness cannot see that. The skill tells the engineer, and the plan challenge can say it.
- The engineer changes spec text that is not a criterion, under a named criterion. The harness
  checks criteria only. Your spec approval shows the diff.
- Old installed harness: it posts choices without points, as today.
- The new step on GitHub needs the project's workflow to allow it. Checked during the build: if
  `vidhi-pipeline.yml` lists step names, the upgrade note says so.

## Changes

- `core/steps.py` (with its step names, what comes next and the status phases): the new step. `core/questions.py`, `core/choices.py` (new).
- `services/choices.py` (new), `services/questions.py`, `services/gates.py`,
  `services/around_step.py`, `core/pipeline.py`, `services/pipeline_plan.py`.
- `services/part_plan.py`, `services/plan.py`, `core/plan_standing.py`.
- `skills/choice-challenge/` (new), `skills/plan`, `skills/plan-challenge`, the plan template.
- `docs/system/`, `docs/product/`, CHANGELOG, the project template.

One PR: this plan, then failing tests, then code. No new dependency or outside system, so no ADR.

## Tests

- AC1, Promise 1, Promise 2: each missing point, a missing recommendation, a bare letter.
- AC2, Promise 3, Promise 6: ask, challenge, then the question with the view; no finding, plan still
  unread.
- AC3, Promise 5: a challenge out of turns, and one that leaves a heading out.
- Promise 4: the pipeline's next step and each gate while a choice is kept back.
- AC4: no harness test (a judgement of the AI); the skills and template are checked for the words.
- AC5, Promise 8. AC6, Promise 9: named but unchanged, changed but not named.
- AC7, Promise 11: both approvals asked again, in that order.
- AC8, Promise 7, Promise 10: a spec edit with no reason; "none" with an edit.
- AC9, Promise 10: "not possible" with and without a change.
- Promise 13: a run that changes AC3 and is cut off, then run again, checked through the
  pipeline's next step as well as the gates. Promise 14, Promise 15, Promise 16.
- Promise 12: the existing plan and question tests pass unchanged.

## Non-behavioural criteria

- [ ] Lint, format, types, layer check and tests pass in CI.
- [ ] At least 80% of changed lines covered.
