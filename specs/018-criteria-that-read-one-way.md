# 018: Criteria that can only be read one way

- **Status:** approved (built)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 candidate (the owner decides the milestone)
- **Technical plan:** `docs/plans/018-criteria-that-read-one-way.md` (written by the engineer after
  the ACs are approved)
- **Plan review:** not needed (rule and template text only; the owner may say otherwise)
- **Source:** issue #83 decisions 2, 3 and 4, the owner's decisions of 2026-12-17 in the project
  thread. Split from issue #83 with specs 017 and 019.

## Goal

In every project that uses the harness, the engineer, the tests and the review read each criterion
the same way the owner did when approving it, so the same point is not argued again at review.

## Who it is for

- **The owner of each project that uses the harness**, who approves specs.
- **The product owner** (team role), who writes them.

## Out of scope

- Format checks of the spec (spec 017).
- Splitting requirements (spec 019).
- Rewriting specs already approved.

## Journeys

1. **A clear criterion.** Each criterion says who does what and what they see, with numbers or
   exact text where a word could be read two ways.
2. **Failures specified.** For each thing the feature depends on, the spec says when a problem is
   caught and what the message tells the user.
3. **Shared words.** The spec uses the project's glossary. A new word is added to it in the same
   PR; a project with no glossary starts one.

## Assumptions

- The glossary is a "Words used" table on the index page of the project's product pages.

## Acceptance criteria

- **AC1** Each criterion states one behaviour: who acts, what they do and what they observe.
  (issue #83 decision 2)
- **AC2** A word such as fast, clear, easy or properly appears in a criterion only with a number or
  the exact text that makes it testable. (issue #83 decision 2)
- **AC3** A criterion the product owner judges cannot be shown by a scenario is marked so in the
  spec with the reason, so the owner sees it before approving. (issue #83 decision 2, spec 007 AC9)
- **AC4** For each input, setting or access the feature depends on, the spec has a criterion that
  says the problem is found before any change is made and before slow or costly work starts.
  (issue #83 decision 3)
- **AC5** For each such problem, the spec has a criterion that says the message names what failed
  and what to do about it. (issue #83 decision 3)
- **AC6** When the feature can find several problems at once, the spec has a criterion that says
  they are reported together. (issue #83 decision 3)
- **AC7** A word used in a spec with a meaning the glossary says it never has is a blocking finding
  at review. (issue #83 decision 4)
- **AC8** A new term a spec relies on is defined in the spec and added to the glossary in the same
  PR. (issue #83 decision 4)
- **AC9** In a project with no glossary yet, the PR of the first spec that needs a term starts one.
  (issue #83 decision 4, edge case: a new project)
- **AC10** A new spec starts from a template that has the plan-review statement, which reads
  needed unless the owner decides otherwise. (issue #83, spec 012 AC11 and AC12)

## Decisions

- Owner, 2026-12-17, project thread: the six rule changes of issue #83 agreed.
- Builds on spec 002 AC3, spec 005 AC11 and spec 007 AC9. Replaces no criterion.
