# Plan 071: A harmless plan problem can be accepted as a risk, technical design

Technical plan for `specs/071-a-harmless-problem-can-be-accepted-as-a-risk.md`.

## The problem

The engineer can answer a plan finding in two ways: change the plan, or say the finding is wrong.
There is no answer for "true, but it does not matter". On PR 286, a description with a stray
backtick could count a PR for the wrong ticket. The only harm was one wrong figure, yet each fix
caused the next finding, and nine findings were about that one part.

## How it works

```mermaid
flowchart TD
  C[Lead engineer: finding P1] --> E{Engineer answers}
  E -->|true, matters| R[Revise the plan]
  E -->|wrong| D[Disputed: owner rules]
  E -->|true, harmless| P[Proposed risk with a harm line, listed in the plan]
  R --> S[Self-check of the revised plan]
  P --> S
  S --> V[Next challenge: agrees with each harm line, or says the worse harm]
  V --> L[Harness posts the risk list]
  L --> O{Owner}
  O -->|/approve-plan or /dismiss P1| A[Accepted risk: closed]
  O -->|/uphold P1| R
```

The one rule that holds this together: **a plan is not "read" while a proposed risk is in no risk
list.** So a failed run, a lost comment or a late proposal all lead to one more challenge, never to
an approval of something you did not see.

1. The engineer runs `harness-ledger move <pr> P1 proposed --harm "..."` and lists P1 in the plan.
2. The next plan challenge writes a section "Risk P1": it agrees, or says what the worse harm is.
   A case that is really about security is marked, which puts it back to "has to be handled".
3. The harness posts one comment, the risk list: each proposed risk, its harm line, that section,
   and the two comments the owner can write. Then it asks for the plan approval as today.
4. `/approve-plan` closes every listed risk, then saves the approval in one comment that also says
   "Accepted as risks: P1."
5. An approval that came before a risk was listed gets the reply that says so. The new list the
   reply speaks of is posted by the next challenge, a few minutes later, not inside the reply.

## Approaches

**A. A new finding state, "proposed", plus a harm line (chosen).** An accepted risk is then an
ordinary dismissed finding that also has a harm line.
- For: "closed" keeps its meaning, so marking a PR ready, round limits and `/dismiss` work with no
  new case. Every place that must treat a proposed risk differently names it, so it can be found.
- Against: a harness older than this cannot read the findings of a PR that has a risk.

**B. Treat a proposed risk as a disputed finding with a harm line.**
- For: `/uphold` and `/dismiss` already work on disputed findings.
- Against: a disputed finding stops the pipeline at once, blocks the ready mark and sets a label.
  Each of those would need "except a risk". Missing one stops the owner for nothing.

**C. Keep risks only in the plan's text.**
- For: no change to the findings record.
- Against: the finding stays open for ever, and the next challenge raises it again.

**When the list is posted.** Only after a finished challenge (chosen). The other way, posting it
again inside the reply to an early approval, saves a challenge in rare cases, but can show a risk
with no view from the lead engineer and needs a second piece of code that posts lists.

**Where the lead engineer's view comes from.** A heading per risk in the challenge comment, which
the harness already does for its two questions, is reused. The other way, a new command that stores
the view on the finding, adds a command and a field for text that is only shown once.

## The choice

A. It costs one new finding state, one field and one comment kind, and no extra team run. What is
given up: an older harness cannot read the findings of any PR that ever had a risk, merged ones
included. A project that moves back a version would see "Unknown finding fields", and the metrics
file would stop updating until it moves forward again.

## Design

- **The findings record** (`core/ledger.py`) owns the states and the allowed moves: open or
  accepted to proposed; proposed to dismissed, upheld, resolved or open. The harm line is written
  once, when a finding is proposed.
- **A new `core/risks.py`** holds the text rules only: the harm line's limits, the "Accepted
  risks" lines of a plan, the risk list comment and its hidden line, and which risks are listed.
- **A new `services/risks.py`** posts the list and accepts the listed risks. It is the one place
  that turns a proposal into an accepted risk on approval. An accepted risk is a dismissed finding
  that has a harm line and is not about security.
- **Where the plan stands** (`core/plan_standing.py`) is the only place that decides whether an
  approval counts. It learns that a listed proposed risk does not hold an approval back, and that
  an unlisted one means the plan is not yet read.

Each part has one job. "Which findings does the engineer still owe an answer for" stays in one
place. Another kind of answer later would be another state in the same table.

## What could break it

| Future change | What would break | How likely | Known from | Handled or accepted |
|---|---|---|---|---|
| Risks for code or test findings | Only plan findings can be proposed, and only an approval closes them | Possible | Spec out of scope | Accepted: the state and list are not tied to plans, the trigger is |
| A second way to approve a plan | It would not close risks | Low | One approval command today | Handled: closing sits where the approval is saved |
| The second spec of issue 291 (stop on a second problem) | It needs "drop" and "accept" as owner choices | Certain | Issue 291 | Handled: it can reuse the proposed state |
| The owner edits the findings comment by hand | A proposed finding with no harm line | Low | The record allows hand edits | Handled: the record is refused with the reason |
| Two runs write the record at once | One change is lost | Low | Same as every record change today | Accepted, no worse than today |
| An older harness reads the record | Refuses it, also on merged PRs | Low | New state and field | Accepted, see The choice |

## Promises

1. A finding moves to proposed only from open or accepted, only for a plan finding that is not
   about security and was never upheld, with a harm line of 1 to 150 characters on one line, and
   only by the engineer or an approver. The line may hold no hidden line and no owner command,
   because the harness posts it under its own name.
2. A ledger with no risk is written exactly as today, so older versions can still read it.
3. A plan step is not finished while "Accepted risks" misses a proposed or accepted risk, words its
   harm line differently, or names a finding that is neither (and was not marked fixed).
4. A finished plan challenge must have a "Risk P<n>" section for each proposed risk.
5. `harness-ledger security <pr> <id>`, for the lead engineer only, marks a plan finding as about
   security and reopens it when it is proposed. It runs inside the container too.
6. The risk list is posted after each finished challenge that leaves a proposed risk, and only
   then. While a proposed risk is in no list, the plan counts as not yet read.
7. A listed proposed risk is not counted as open for the approval, is not sent back to the engineer
   and is not named by the "plan findings are still open" messages. An unlisted one still goes back
   to the engineer unless a finished plan run came after the challenge.
8. Saving the approval first closes the listed risks, then posts one comment that records the
   approval and names those listed ids that are now accepted risks (not one that was upheld or
   marked fixed since), so a stop between the two is put right by the next run.
9. The team cannot dismiss a proposed risk or close it through a review; only the lead engineer's
   plan challenge can mark it fixed.
10. An accepted risk stays in the root step counts and is exported as "accepted risk", not as
    dismissed.
11. A plan revised for a finding needs a self-check comment with "What else uses this" and one
    heading per finding the plan was changed for, posted since the last finished plan run.
12. The stop that asks for the approval says that there are proposed risks to read.
13. `/approve-plan` from someone who is not an approver gets one reply saying why while a risk is
    proposed.

## Changes

- `core/ledger.py`: state `proposed`, field `harm` (left out when empty), the moves above,
  `propose` and `mark_security`; `/uphold` and `/dismiss` also act on a proposed finding, and the
  reply says "proposed risk".
- `core/risks.py`, `services/risks.py`: new, as under Design.
- `core/plan_standing.py`: leaves proposed risks out of "open", adds the unlisted ones and their
  reply.
- `services/plan.py`: closes risks before the approval is saved; `check_plan` adds promises 3 and
  11.
- `services/plan_challenge.py`: the "Risk P<n>" check and posting the list.
- `services/owner_commands.py`, `cli/ledger.py`, `core/box_commands.py`: `--harm`, `security`,
  the refusals of promise 9.
- `services/metrics_roots.py` and `services/export.py`: promise 10. `core/pipeline.py`: promise 12.
  `services/plan.py`: promise 13.
- `skills/plan`, `plan-challenge`, `review-tests`, `review`, `qa`: the new answer, the self-check,
  the "Risk" sections, and "do not raise an accepted risk's case again".
- `docs/system/technical-design.md` and `architecture.md`, and the two product pages.

No new dependency and no new outside system, so no ADR.

It is more than about 400 changed lines, so I propose two build PRs: first the risks (AC1 to AC10),
then the self-check (AC11 and AC12).

## Tests

- AC1, Promise 1: each refused form and each allowed one, on the record and through the command.
- Promise 2: a record with no risk has the same text as before.
- AC2, Promise 3: a plan step with a missing line, another wording, an extra id and a correct list.
- AC3, Promise 4: a challenge without a "Risk P1" section does not finish.
- AC4, Promise 5: marking a proposed risk reopens it; the engineer's role is refused.
- AC5, Promise 6, Promise 7, Promise 12: after a challenge the list is posted, the approval is
  asked for and no round limit stop appears, by hand and in the pipeline. A plan run that proposes
  and then fails, with and without a pushed change, leads to the plan step again.
- AC6, Promise 8: an approval after the list closes the risks and names them; one that had not seen
  a risk gets the reply, and the next challenge posts the list with both; a run stopped between
  closing and saving ends right; a risk that was listed and then upheld is not named.
- AC7: `/dismiss` accepts, `/uphold` sends it to the plan step and a new proposal is refused.
- AC8, Promise 9: team dismiss and review "fixed" are refused; a non-approver's comment changes
  nothing and gets a reply; the lead engineer's "resolved" works.
- Promise 13: a non-approver's `/approve-plan` with a risk proposed gets one reply.
- AC9: an accepted risk does not block the ready mark and survives a new plan approval.
- Promise 10: the root step counts and the export of a PR with an accepted risk.
- AC10: no scenario, a judgement of the AI; a test checks that the four instructions say it.
- AC11, AC12, Promise 11: revising without a self-check, with one that misses a finding, and a
  `/revise-plan` with no finding that needs none.

## Non-behavioural criteria

- [ ] Lint, format, types, layer check and tests pass in CI.
- [ ] At least 80% of changed lines covered.
