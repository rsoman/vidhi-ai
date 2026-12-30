# Plan 075: On a second problem in one part, the owner chooses, technical design

Technical plan for `specs/075-the-owner-chooses-on-a-second-problem.md`.

## The problem

The team fixes plan problems one at a time. On PR 286, nine findings were about one thing, how a PR
description is read. Each fix caused the next, and the owner saw none of it until the end. Nothing
in the harness knows that two findings are about the same thing.

## How it works

```mermaid
flowchart TD
  C[Challenge: new finding P2, part X, second after P1] --> Q[Harness asks question 1 on the PR]
  Q --> A{Owner comments}
  A -->|/run-next 1 redesign| R[Plan run: new design for part X]
  A -->|/run-next 1 drop| D[Plan run: part X leaves plan and spec]
  A -->|/run-next 1 accept| K[Harness: P2 is an accepted risk]
  A -->|/run-next 1 others first| O[Plan run: fixes the rest, P2 waits]
  O --> C2[Challenge the changed plan]
  C2 --> Q
  R --> N[Challenge, then approval as today]
  D --> S[Approve the spec again, challenge, approve the plan]
  K --> N
```

The one rule that holds this together: **the second finding stays open until the owner has
answered.** An open plan finding already blocks the approval, the tests and the ready mark, so no
new gate is needed for those.

1. The challenge gives every new finding two new things: `part`, a few words for what the finding
   is about, and `second_of`, the earlier finding's id or empty. A challenge that leaves either out
   does not finish.
2. A second finding also carries the choice, written by the lead engineer: the four points of
   redesign, drop and accept, the recommendation, and the harm line for accept.
3. After a finished challenge the harness posts one comment: a numbered question on one line, in
   the form the team's questions already have, and under it the four points of each option. The
   points are not part of the numbered line, so the existing question reader is not changed.
4. The harness reads the answer itself. No AI guesses what "1 drop" means. It records the choice on
   the finding and strikes the question out.
5. The next plan run does what was chosen. "accept" makes the finding an accepted risk at once, and
   the plan run that follows only adds it to the plan's "Accepted risks".

## Approaches

**A. Numbered question, answered with `/run-next`, read by the harness (chosen).**
- For: the owner learns no new command, and the spec asks for `/run-next`. The answer is read by
  code, so a test can hold every form of it.
- Against: one kind of question is answered by the harness and the others by the engineer. The
  engineer's `harness-questions answered` must refuse the part question.

**B. A new command, such as `/choose P2 drop`.**
- For: no shared numbering, and no question the engineer must not touch.
- Against: one more command to learn, to block for the team and to add to the pipeline's triggers.
  The spec would have to change.

**C. The engineer reads the answer, as for other questions.**
- For: almost no code.
- Against: "accept" closes a finding for good. An AI that misreads "others first" as "accept" would
  drop a real problem without the owner knowing.

**Answering by finding id (`/run-next P2 drop`), with no question number.** Less code: no
numbering, no strike-out and no refusal in `harness-questions answered`. Rejected only because the
approved spec says `/run-next 1 drop` and "the same number". Say so if you would rather change the
spec.

**Where "same part" is decided.** The lead engineer states it (chosen). The harness cannot compare
meanings. Comparing the two part names as text was rejected: the owner said matching names is not
enough, and two wordings for one part would slip through.

## The choice

A, with the lead engineer's judgement recorded as data. No extra team run. What is given up: the
harness trusts `second_of`. A lead engineer that always leaves it empty never triggers the question,
and no check can prove it should have. As with accepted risks, an older installed harness cannot
read the findings of a PR that has these new fields.

## Design

**What is stored.** A finding gets one optional value, `part_call`, with: `part`, `second_of`,
`choice` (the three options, the recommendation and the harm line; only on a second finding) and
`chosen` (empty, redesign, drop, accept or others). It is left out of the record when absent, so
other PRs read as before. It lives in its own module, `core/parts.py`, because the ledger module is
already over the size limit.

**One choice per part.** A part is the chain of findings linked by `second_of`, and the choice sits
on the first second finding of the chain. While the question is open (`chosen` empty or "others"),
a later finding in the chain joins it: no second question. After "accept", a later finding in the
chain is again a second problem and gets a new question of its own, so nothing is accepted without
you. After "redesign" or "drop" the chain is closed: a `second_of` pointing into it is refused, so
the next problem there counts as a first one.

**Held findings.** All findings of a chain are held while its `chosen` is empty or "others". A held
finding:
- needs no answer in the plan step, and the engineer cannot dispute it, accept it or offer it as a
  risk;
- is not counted in "the engineer still has to answer", so the pipeline does not send it back.

**Who may write it.** Only `harness-ledger add` in a plan challenge writes `part`, `second_of` and
`choice`, and only the harness writes `chosen`, from an approver's comment.

**The answer.** The harness looks in `/run-next` and `/revise-plan` comments of approvers for the
question's number followed by `redesign`, `drop`, `accept` or `others first`. Exactly one of them
counts. None or two: nothing changes and the question is posted again under its number. Anyone
else's comment gets one reply saying why. This runs where the other owner commands are applied, so
it works by hand and in the pipeline.

Each answer is handled once. The harness notes it in its own comment, with the id of the owner's
comment and the question number. Without this, `hold` would empty `chosen` and the next run would
read the old answer again. The newest answer wins. The note does not count as answering a
`/revise-plan`, so its change lines still reach the plan step.

**The pipeline.** After a challenge, a question with no answer is a stop that waits for the owner,
checked after a waiting `/revise-plan` or unfinished plan and before the limit on rounds. An answer counts like a ruling: the plan step has something to
do again even when a plan run already followed the challenge. Each answered question allows one
more challenge past the limit. "others first" is followed by a plan run for the other findings and
then, when only held findings remain, by the same stop.

**The plan step, per choice.**
- redesign: the plan must have a section "Redesigned parts" with a line for the finding
  (`- P2: what the new design replaces`), and the finding needs an answer as usual.
- drop: for this run only, the engineer may write `specs/` and `docs/product/`. Today the tool
  guard and the after-step check both forbid it; both get the same exception. After the answer,
  once a plan run has started changing specs or product pages (seen in the run records and the
  PR's commits), a spec approval counts only when given after that drop run finished. Until then the
  plan step is let through both spec checks (approval present, criteria unchanged), so a run that
  died half way can be run again. The pipeline has its own two spec stops before the plan step;
  they are skipped too while a drop is unfinished, so it picks the plan step again. Before any such
  change, the old approval still counts, so the run can start.
- accept: the finding is already an accepted risk; the plan run lists it like any other. No plan
  approval counts until a plan run has finished after the answer, so the list cannot be skipped.
- cannot do it: the engineer runs `harness-ledger hold <pr> P2 --reply "why"`, which empties
  `chosen`, posts the reason and asks again.

**Security.** The add is refused when a security finding's choice offers accept. When a finding is
marked security later, "accept" is refused and the question is posted again with two options.

**Withdrawal.** An approver's `/dismiss P2`, or the lead engineer marking it fixed, closes the
finding, and the harness strikes the question out. Moving a finding from open to fixed is not
allowed today; it becomes allowed for held findings, by the lead engineer only. A withdrawn choice
releases the whole chain, so the first finding is answered as usual. If the chain still has another
open second finding, the choice moves to it and it is asked about.

**Early approval.** `/approve-plan` while a question is open gets "This approval does not count
while the question on P2 is open." Team moves that would close or answer a held
finding in any other way are refused.

## Promises

1. A plan challenge whose new finding has no part, or does not say whether it is a second problem,
   does not finish, and says which finding. A refused `add` is remembered, so writing the two
   headings afterwards does not finish the step without the finding.
2. `second_of` naming an unknown finding, itself, a finding of another step or one rejected as wrong
   is refused.
3. A second finding without all four points for each offered option, a recommendation among them
   and, when accept is offered, a harm line, is refused.
4. A finished challenge with a new second finding posts exactly one numbered question per held
   part; an unfinished one posts none.
5. The question stops the work before the round limit does, by hand and in the pipeline.
6. Only an approver's answer counts; a bad answer changes nothing and repeats the question, and
   each comment gets at most one reply.
7. The engineer's commands cannot answer, dispute, accept or propose a held finding, and
   `harness-questions answered` refuses the part question's number.
8. "others first" lets the plan step finish with the held finding unanswered; no approval counts
   and the tests do not start.
9. "accept" makes the finding an accepted risk from the one comment; it is refused for security.
10. "redesign" is not finished without the "Redesigned parts" line.
11. After "drop", a plan run may change specs and product pages, and the earlier spec approval no
    longer counts. Without "drop" such a change still fails the step.
12. `harness-ledger hold` asks the question again and changes nothing else.
13. A PR with no second problem behaves as today, and findings without the new value are written as
    before.
14. A part has at most one open question. An answer is applied once, also after `hold`.
15. No finding stays held without an open question.

## What could break it

- The lead engineer writes four points that are empty words. The harness checks they are there, not
  that they are good. Spec 076 adds a second reader for other choices, not for this one.
- A part name that changes between rounds. It does not matter: only `second_of` links findings.
- Two parts in one challenge: two questions, answered in one comment (`1 drop 2 redesign`).
- A plan run may change specs for a drop. A wrong edit there is caught only by you, when you
  approve the spec again.
- Older installed harness on another computer: it fails to read these PRs' findings.

## Changes

- `core/parts.py` (new): the value, its checks, held findings, the question text, reading answers.
- `core/ledger.py`: the one optional value.
- `services/parts.py` (new): post the question, apply answers, `hold`, strike out.
- `services/owner_commands.py`: apply answers with the other commands; refusals on held findings.
- `services/plan_challenge.py`: promise 1 and posting. `services/plan.py`: held findings, promises
  10 and 11.
- `core/plan_standing.py`, `core/pipeline.py`, `core/spec_approval.py`: the stop, the extra round,
  the lapsed spec approval.
- `cli/ledger.py`, `core/box_commands.py`: `hold`. `cli/hook.py`, `core/guard.py`: the drop exception.
- `skills/plan`, `skills/plan-challenge`; `docs/system/`; product page rows.

`services/plan.py` and `services/gates.py` are a few lines under the size limit, so the new logic
goes in the new modules and they only call it. No new dependency or outside system, so no ADR.

One PR, as agreed: this plan, then failing tests, then code.

## Tests

- AC1, Promise 1, Promise 2: challenges that leave out part or second_of, and each bad reference.
- AC2, Promise 3, Promise 4, Promise 5: each missing point; one question per part; the stop at the
  third challenge.
- AC3, Promise 5: an answer after a finished plan run still runs the plan step; one more challenge.
- AC4, Promise 7, Promise 8: "others first" end to end; each refused engineer move.
- AC5, Promise 6: a stranger, "maybe", two options.
- AC6, Promise 10. AC7, AC8, Promise 9 (also `/revise-plan 1 accept`). AC9, Promise 11, with a drop
  that no criterion names, through the tool guard, and with a run that dies after the spec edit,
  checked through the pipeline's next step as well as the step gates.
- AC10: `/dismiss` and the lead engineer's "resolved" strike the question.
- Promise 14: a third finding in an open part; answer, `hold`, then an unrelated command; a later
  finding after "accept".
- Promise 15: `/dismiss` and "resolved" on the second finding, with and without another in the chain.
- AC11, Promise 12: `hold`.
- Promise 13: the existing plan tests pass unchanged.

## Non-behavioural criteria

- [ ] Lint, format, types, layer check and tests pass in CI.
- [ ] At least 80% of changed lines covered.
