# Plan 081: A plan the owner approves from one page

Technical plan for `specs/081-a-plan-the-owner-approves-from-one-page.md`.

## For the owner

### The problem

A plan asks you to read its approaches and design before you can approve it. For example, plan 080
ran well over a page before its build detail started. A choice listed only in the detail can be
approved without being seen.

### How it will work

The team writes a plan in two parts: this kind of page, then a build sheet. The harness counts
this page's words and checks that every heading is filled. A plan that fails is refused with one
message, and you are not asked to approve it. While a plan question of yours is open, no approval
counts.

### What you see, risk and pay

- You see: a page like this one in every plan.
- You risk: a choice wrongly judged as not costly stays in the build sheet. The plan challenge is
  the only guard against that.
- You pay: more tokens per plan (not measured), and one upgrade step. A project with its own plan
  template must add the new headings, or its next plan is refused.

### Choices

None of them is costly, so none was asked. The plan's headings are checked by code; whether a
choice is costly is judged by the plan challenge.

### Not tried

A trial run inside a real plan step on GitHub. The guard's rules were tried and allow an engineer
to run a script from a temporary folder. If the real run refuses it, the team can only mark such
things "Not tried".

## Build sheet

## How it works

```mermaid
flowchart TD
    P[plan step writes the plan] --> C{page within 400 words and no heading missing?}
    C -- no --> R[refused, every gap in one message]
    C -- yes --> L[lead engineer challenges it]
    L --> Q{plan question open?}
    Q -- yes --> N[an approval does not count]
    Q -- no --> A[owner approves]
```

## Approaches

**A. Check the new shape in code, judge the content in the challenge (chosen).**
- What you get: a long page or a missing part is always caught.
- What it adds: a change to one checker and its messages.
- What can go wrong: a heading filled with empty words passes the code.
- When this recommendation would be wrong: if plans were never longer than a page anyway.

**B. Only instruct the team and the challenge.**
- What you get: no code.
- What it adds: longer instructions.
- What can go wrong: the limit is broken and nothing notices. AC2 and AC10 cannot be met.
- When this recommendation would be wrong: if the limit were advice and not a rule.

**C. Keep the plan in two files, one for the owner.**
- What you get: nothing to count inside a file.
- What it adds: a second file, and approval that covers both.
- What can go wrong: the two drift apart.
- When this recommendation would be wrong: if the build sheet grew too large for one file.

## The choice

A. The checker for a plan's headings exists and only learns a new shape. What is given up: plans in
the old shape are refused when revised.

## Design

| Part | Its one job | Must not |
|---|---|---|
| `core/document_parts.py` | say what is missing from a plan, and count the page's words | read files or post |
| `services/plan_refusal.py` | word one refusal and post it | decide what a plan needs |
| `core/plan_standing.py` | say why an approval does not count, now also for an open question | read GitHub |
| skills and templates | what the team writes and the challenge checks | repeat the limit's code |

Nothing is repeated: the headings and the limit are stated once in code; templates show them. A
new required heading is one entry in a list.

## What could break it

| Change | What breaks | How likely, from | Handled |
|---|---|---|---|
| A project's own plan template | its plans are refused | likely for such projects, `skills/plan` step 3 | CHANGELOG upgrade note; the message names the headings |
| Plans written before release | a revision is refused | certain if revised | intended by AC13; unrevised plans are not checked |
| Heading text changed later | tests, templates and skills must change together | unlikely | a test reads the template and passes it through the checker |
| A page in another language without spaces | the word count is too low | unlikely, the harness's texts are English | accepted |

## Reuse

`core/named_parts.py` reads headed parts and reports empty ones: reused. `core/question_record.py`
reads open questions: reused for AC3. `refuse_plan` posts refusals: reused with new words. Written
new: only the word count, because nothing counts words today.

## Walkthrough of one case

A plan for an export is pushed with a 450 word page and no "Reuse". The step's check reads the
plan, finds both, and posts: "The plan does not count. Missing: Reuse. The owner's page has 450
words and the limit is 400. Fix all and comment `/run-next`." with the hidden line that holds back
approvals. You comment `/run-next`, the plan step shortens the page, the challenge reads it, and
you are asked.

A failure: you comment `/approve-plan` while question 2 is open. The reply is "This approval does
not count: question 2 is still open. Answer it with `/run-next`, then approve again." Nothing else
changes.

## Parts

- `plan_problems(text, small) -> list[str]` (`core/document_parts.py`): one job, list what stops a
  plan's shape. Headings: `## For the owner` with `###` The problem, How it will work, What you
  see, risk and pay, Choices, Not tried; `## Build sheet`; then `##` How it works, Approaches, The
  choice, Design, What could break it, Reuse, Walkthrough of one case, Parts, Promises, Changes,
  Tests. Small plan: the page, then The choice, Reuse, Promises, Changes, Tests. Missing headings
  come back as one "Missing: a, b" entry. It must not know how the message is worded beyond that.
- `page_words(text) -> int` (same module): words between `## For the owner` and `## Build sheet`,
  hidden lines and the `## Accepted risks` section left out. Limit constant 400.
- `refuse_plan` (`services/plan_refusal.py`): passes on one message ending "comment `/run-next`".
- `PlanStanding.open_questions: tuple[int, ...]` (`core/plan_standing.py`): numbers of open plan
  step questions that are not about a part. Any makes the standing unapproved, and
  `early_approval` returns the AC3 reply.

No new class, interface or dependency. No difference between operating systems.

## Promises

1. A new or revised plan must have the headings above, or it does not count.
2. A page over 400 words does not count; exactly 400 counts.
3. Every missing heading and the word count come in one message that says to comment `/run-next`.
4. No plan approval counts while a plan step question is open, and the reply names its number.
5. The plan, plan challenge and hand-run instructions ask what AC3 to AC9 ask.
6. Plans approved earlier and not revised stay approved.
7. The product pages, system pages, templates and changelog change with the code.

## Changes

Each step starts with its failing tests.

1. `core/document_parts.py`: the new headings, the word count.
2. `services/plan_refusal.py`: the message of AC2 and AC10.
3. `core/plan_standing.py`: open questions hold back approval.
4. `templates/plan.md` and `docs/plans/_template.md`: the new shape.
5. `skills/plan`: the two parts, ask costly choices before finishing, trial code only in a
   temporary folder, "Not tried". Step 4's "no code" gets that one exception.
6. `skills/plan-challenge`: the blocking finding of AC4.
7. `rules/hand-run.md` and `rules/roles/engineer.md`: the plan lines of AC12.
8. `docs/product/build.md` (BUILD-52 to history), `docs/system/`, `CHANGELOG.md` with the upgrade
   note.

Existing tests that build plans in the old shape change to the new one. Each is named in the PR.

## Tests

- AC1, Promise 1: a complete plan passes; each heading left out alone is named; the template passes.
- AC2, Promise 2: 400 words pass, 401 are refused with both numbers; the risk list is not counted.
- AC3, Promise 4: an approval with an open question gets the reply and does not count; after the
  answer a new one counts. The skill asks costly choices before the plan is finished (text pinned).
- AC4, Promise 5: the challenge skill names the blocking finding (text pinned).
- AC5, AC6, AC7: the headings are required (AC1 test); the skill says what each holds (pinned).
- AC8, AC9, Promise 5: the skill's trial and "Not tried" sentences (pinned); the guard allows a
  script in a temporary folder and refuses one in the repository for the engineer.
- AC10, Promise 3: two gaps and a long page give one message with `/run-next`.
- AC11: a small plan with its five headings passes; one of them left out is named.
- AC12, Promise 5: the hand-run rules hold the plan lines (pinned).
- AC13, Promise 6: an unrevised old plan with an approval still lets the tests step run.
- Promise 7: the existing page and system page tests.

## Non-behavioural criteria

- [ ] Lint, format, types, import rules and tests pass in CI.
- [ ] At least 80% of changed lines covered.
