# 017: Specs right the first time

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.2.0 candidate (the owner decides the milestone)
- **Technical plan:** `docs/plans/017-specs-right-the-first-time.md` (written by the engineer after
  the ACs are approved)
- **Plan review:** needed (the spec check is new code)
- **Source:** issue #83, the owner's decisions of 2026-12-17 in the project thread, recorded on
  the issue.

## Goal

The owner approves a spec once and does not give the same feedback again later. Problems in a
spec show up before the approval, in every project that uses the harness, not at the test or review step: a check finds format problems at
once, criteria are written so they can only be read one way, failures are specified, and a
requirement that is really several requirements is split before it becomes one large spec.

## Who it is for

- **The owner of each project that uses the harness**, who approves specs and wants fewer review rounds on the work built from them.
- **The product owner** (team role), who writes the issues and specs.

## Out of scope

- Rules for the other steps (plan, tests, code, review). Each step is reviewed on its own later
  (owner, 2026-12-17).
- Measuring tokens, feedback loops and output quality. That is a separate issue.
- Rewriting specs that are already approved. The new rules apply to specs written from now on.
- Judging whether a criterion is good enough. The check finds format problems; the owner still
  judges the content at the gate.

## Journeys

1. **A spec with a format problem.** The product owner writes a spec, runs the spec check and gets
   every problem at once, each with its line and how to fix it. It fixes them and opens the spec
   PR only when the check passes. On GitHub the same check runs on the PR.
2. **A clear spec.** Each criterion says who does what and what they see. Each failure the feature
   can meet has a criterion that says when it is caught and what the message tells the user. The
   owner reads the spec once and approves it.
3. **Several requirements in one line.** The owner writes "the app should do X, also have Y, and
   we need to update Z". Before its first question the product owner says it sees three
   requirements and proposes one issue for each, in order and with dependencies. The owner agrees,
   merges two, or drops one. Each issue then gets its own spec.
4. **A spec that grows too large.** While checking an issue, the product owner sees that it would
   need more than 12 criteria. It proposes a split in its question round instead of writing one
   large spec.

## Assumptions

- The glossary is a "Words used" table on the index page of the project's product pages. A
  project that has none yet gets one from the first spec that needs a term (AC9).
- "Open decision" means a question in the spec still waiting for the owner's answer. A decision
  already answered, labelled as the owner's decision, is not open.

## Acceptance criteria

- **AC1** The product owner runs the spec check before it opens a spec PR, and opens the PR only
  when the check passes. (issue #83 decision 1)
- **AC2** In every project that uses the harness, the spec check also runs on GitHub on every PR
  that adds or changes a spec, and fails the PR when a spec has a problem. A project gets it with
  the harness, without writing it itself. (issue #83 decision 1)
- **AC3** The check finds each of these problems: a required section missing; criteria not
  numbered from 1 without gaps or repeats, or not in the standard criterion form; a criterion
  that names no source; no statement of whether a plan review is needed; an open decision left in
  the spec; an em dash. (issue #83 decision 1, spec 012 AC11)
- **AC4** The check reads the whole spec before it reports, and reports all problems together, each
  with its line and what to change. It does not stop at the first problem. (issue #83 decision 1, the
  architecture rule on failing early)
- **AC5** Only specs the PR adds or changes are checked. An older spec that does not meet the new
  rules does not fail a PR that leaves it alone. (edge case: specs approved before this one)
- **AC6** Each criterion states one behaviour: who acts, what they do and what they observe. A
  word such as fast, clear, easy or properly appears only with a number or the exact text that
  makes it testable. (issue #83 decision 2)
- **AC7** A criterion the product owner judges cannot be shown by a scenario is marked so in the
  spec with the reason, so the owner sees it before approving. (issue #83 decision 2, spec 007 AC9)
- **AC8** For each input, setting or access the feature depends on, the spec has a criterion that
  says: the problem is found before any change is made and before slow or costly work starts; the
  message says what failed and what to do; several problems found together are reported together.
  (issue #83 decision 3)
- **AC9** A spec uses the glossary's words with the glossary's meanings. Using a word with a
  meaning the glossary says it never has is a blocking finding. A new term the spec relies on is
  defined in the spec and added to the glossary in the same PR; a project with no glossary yet
  gets one in that PR. (issue #83 decision 4, edge case: a new project)
- **AC10** When an issue would need more than 12 criteria, or would change more than one
  capability, the product owner proposes a split in its question round. When the owner keeps it
  whole, the spec says so and why. (issue #83 decision 5)
- **AC11** When the owner's line holds more than one separate requirement, the product owner names
  each before its first question and proposes one issue for each, in order and with dependencies.
  The owner can agree, merge, split or drop items, and no issue is created before the owner's yes.
  A requirement counts as separate when it could ship alone and still be useful; parts that only
  make sense together stay one issue, and the product owner says why. (issue #83 decision 6)
- **AC12** When an issue that reaches the spec step still holds more than one independent goal,
  the product owner asks to split it in its question round instead of writing the spec. (issue #83
  decision 6)

## Decisions

- Owner, 2026-12-17, project thread: all six rule changes agreed; 12 criteria as the split point
  was proposed by Claude as a starting number.
- Builds on spec 002 (AC3 to AC5), spec 005 (the interview and the cross-spec check), spec 007 AC9
  (criteria not testable by a scenario) and spec 012 AC11 (each spec states whether it needs a
  plan review). It replaces none of their criteria.
