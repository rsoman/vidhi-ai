# Plan 062: Plans and walkthroughs explain the design, not the files

For `specs/062-plans-and-walkthroughs-explain-the-design.md` (#251). This plan is written the way it
asks for.

## The problem

The plan and walkthrough templates ask for files. "File by file" is the walkthrough's main part, and
the plan's parts are contract, changes and tests. For example, in PR 249 the design question (where
should sign-in decisions live) came up in code review, after the code was written.

## How it works

The templates and instructions ask for the new parts, and the harness checks that they are there
when the step ends.

```mermaid
flowchart TD
  S[Plan or walkthrough step ends] --> C{Needed parts there<br/>and not empty?}
  C -- yes --> O[Step is ok]
  C -- no --> M[Step is not ok;<br/>one comment names the missing parts]
  M --> P[For a plan: a note that<br/>no approval counts until a complete plan]
  P -- a later complete plan --> O
```

1. The engineer writes the plan from the new template.
2. The harness reads its headings. A spec that needs no plan review needs only three of the opening
   parts. Promises and tests stay as they are.
3. A rejected plan leaves a hidden note on the PR. An approval does not count while the note is
   newer than the last complete plan.
4. A walkthrough is read the same way, from its comment. "Where to look" may name 10 files.

## Approaches

**Who judges:**

| Approach | For | Against |
|---|---|---|
| A. Code checks that the parts exist; the lead engineer and you judge them | Cheap, certain, no extra run | A part can be there and say little |
| B. A Claude run scores each plan | Catches weak parts | Costs a run each time, and its verdict varies |

**How "no approval after a rejected plan" is known:**

| Approach | For | Against |
|---|---|---|
| A. The harness leaves a note when it rejects | Old approved plans have no note, so they stay approved | One more kind of hidden line |
| B. Read the plan file again at approval time | No note to keep | Plans approved before this release lack the parts and would stop counting |

## The choice

A for both. You give up any automatic judgement of quality: a thin "Approaches" passes the check, and
only the challenge and you stop it.

## Design

- **Named parts** (from plan 061): the one heading check, used by issues, plans and walkthroughs.
- **The plan check** already lists what is wrong with a plan; it gets the part list for this spec,
  full or small, and writes the note when it rejects.
- **The plan's standing** (which approval counts) reads the note, so the reply to an early approval
  comes from the same place. The **gate before the tests step** and the pipeline's choice of next
  step read it too, because a spec that needs no plan review never asks about approval.
- A plan run that stops early can leave half a plan. The same check runs then and leaves the note.
- **The step result check** already decides whether a walkthrough was posted; it also reads its
  parts.
- The words of each part live in the templates. The code holds only the names.

## What could break it

| Change | What breaks | How likely, and known from | Answer |
|---|---|---|---|
| A project has its own plan template | Its plans are rejected | Possible, the plan skill prefers the project's template | The message names the missing parts; release note. The parts are not configurable, so plans stay comparable |
| A part is renamed in a template but not in the code, or the reverse | Every plan is rejected | Likely over time | A test checks the shipped templates against the code's lists |
| A heading inside a code block or a quoted plan | Counted as a part | Possible | The check skips fenced blocks and quotes |
| A walkthrough longer than one GitHub comment | It cannot be posted | Possible for large PRs | Not new; without "file by file" it gets shorter |
| Parts become ritual text | Plans pass and help nobody | The real risk, and code cannot see it | The challenge raises it; if you still find plans empty, the next step is approach B |

## Changes

One PR, stacked on plan 061's: `templates/plan.md`, `docs/plans/_template.md`,
`templates/walkthrough.md`, `skills/plan`, `skills/plan-challenge`, `skills/walkthrough`,
`agents/engineer.md`, `rules/core/writing.md`; `services/plan.py` and `core/plan_standing.py` (the
check and the note); `services/gates.py`, `services/pipeline_plan.py`, `services/around_step.py`;
`core/step_result.py` (the walkthrough's parts); product and system pages;
release note.

## Promises

1. A full plan and a small plan each have their own list of needed parts.
2. A rejected plan or walkthrough makes the step not ok, with one comment naming every missing part.
3. After a rejected or half-written plan no approval counts until a complete one; the tests step
   waits, also for a spec that needs no plan review.
4. A plan approved before the release stays approved.
5. The shipped templates pass their own check.

## Tests

- AC1, Promise 1: a full plan with each part missing in turn, and out of order.
- AC2, AC3, AC4: the plan instructions and template ask for these.
- AC5, Promise 1: a small spec with three parts, tests and promises passes.
- AC6, Promise 2: a walkthrough with each part missing.
- AC7: 10 and 11 files.
- AC8, Promise 2, Promise 3: a rejected revision, then `/approve-plan`, then a complete one.
- AC9: the challenge instructions hold the reasons.
- AC8, Promise 3: a small spec with a rejected revision; a plan run that did not finish.
- AC10, Promise 4: an approved old plan with no note still starts the tests step.
- Promise 5: each template is read by the check.
