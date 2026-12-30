# 062: Plans and walkthroughs explain the design, not the files

- **Status:** approved (owner); built (issue #251)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #251)
- **Technical plan:** `docs/plans/062-plans-and-walkthroughs-explain-the-design.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #251, and the owner's words and answers of 2026-12-24. Changes spec 012 AC2 and
  what a walkthrough holds (spec 002 AC23).

## Goal

Before the build, the owner can discuss how a feature will work and what each choice costs. After
it, the owner can understand the logic of what was built. Neither needs reading file by file.

## Out of scope

- Rewriting plans and walkthroughs that exist.
- Changing the design of existing code.
- When a plan or walkthrough runs, and who approves (specs 012, 046 and 054).

## Journeys

1. **Plan.** The owner reads the problem, how it will work, the choices and their cost, and what
   could break it, then asks questions or approves.
2. **Walkthrough.** The owner comments `/walkthrough` and reads how the feature works, from what a
   user does to what happens.

## Assumptions

- A small change is one whose spec says "Plan review: not needed". Bug fixes have no plan today.
- "A few pointers" means at most 10 files, one line each.

## Acceptance criteria

- **AC1** A plan opens with these parts in this order: "The problem" (with one example), "How it
  works" (the flow step by step, with a diagram), "Approaches" (with what speaks for and against
  each), "The choice" (why, and what is given up) and "Design" (which part is responsible for
  what). Files, types, tests and the plan's promises come after. (issue #251)
- **AC2** When there is only one sensible way, "Approaches" says so and why, and no alternative is
  made up. (owner, 2026-12-24)
- **AC3** "Design" says whether each part has one job, whether any logic is repeated, and how it can
  be extended without rewriting it. (owner, 2026-12-24: SOLID and DRY)
- **AC4** A plan has "What could break it": each future change that would make the design fail or
  need an extensive rewrite, what would break, how likely it is, where it is known from, and
  whether the design handles it or why the risk is accepted. Nothing is built for a requirement
  that does not exist. (owner, 2026-12-24; issue #251)
- **AC5** For a small change, the opening parts may be only "The problem", "How it works" and "The
  choice", and the diagram may be left out. The planned tests and the numbered promises are needed
  as they are today. (owner, 2026-12-24; spec 012 AC2; spec 046 AC10)
- **AC6** A walkthrough has these parts: "What you can do now" (with the criteria it delivers), "How
  it works" (the logic at the level of the feature, with a diagram), "Decisions and trade-offs",
  "What could break it", "Tests", "Asks for you" and "Where to look". It never goes through the code
  file by file, class by class or function by function. (owner, 2026-12-24)
- **AC7** "Where to look" names at most 10 files, one line each. (owner, 2026-12-24)
- **AC8** A plan or walkthrough that misses a part it needs, or has one empty, does not count: the
  step is not ok, and one message names every missing part and how to run it again. After such a
  plan, or such a revision, no plan approval counts, not even for an earlier plan, and the tests
  step does not start until a complete plan is posted. (owner, 2026-12-24: the harness rejects;
  spec 051)
- **AC9** Where a plan is challenged, the lead engineer raises a finding when the flow cannot be
  followed, a trade-off or a likely future change is missing, or the design repeats logic or cannot
  be extended. (issue #251)
- **AC10** A plan approved before this release stays approved. A plan revised after it follows this
  spec. (failure case; spec 012 AC9)

## Decisions

- The harness checks that the parts are there; the lead engineer and the owner judge their quality
  (owner, 2026-12-24).

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Run the plan step for a spec that needs a plan review | The parts, in order, before the file list |
| AC2 | Read the plan instructions | The rule is there |
| AC3 | Read the plan instructions and the rules of both engineers | The three questions are asked |
| AC4 | Read a plan | Each change listed has a likelihood, a source and "handled" or "accepted" |
| AC5 | Run the plan step for a small spec with a stand-in plan of the three parts, tests and promises | The step is ok |
| AC6 | Run a walkthrough | The parts; no section per file |
| AC7 | Let the stand-in list 11 files | `The walkthrough does not count: "Where to look" names 11 files, at most 10. Comment /walkthrough to try again.` |
| AC8 | Let a revision leave out "The choice", then comment `/approve-plan` | `The plan does not count: "The choice" is missing. Comment /revise-plan to have it completed.` The approval gets the same reply |
| AC9 | Read the challenge instructions | The reasons for a finding are there |
| AC10 | Upgrade a project with an approved plan | The tests step starts |
