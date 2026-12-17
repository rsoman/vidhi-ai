# 019: One requirement at a time

- **Status:** approved (built)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 candidate (the owner decides the milestone)
- **Technical plan:** `docs/plans/019-one-requirement-at-a-time.md` (written by the engineer after
  the ACs are approved)
- **Plan review:** not needed (rule text only; the owner may say otherwise)
- **Source:** issue #83 decisions 5 and 6, the owner's question of 2026-12-17 in the project thread
  about a line that holds several requirements. Split from issue #83 with specs 017 and 018.

## Goal

In every project that uses the harness, a requirement that is really several requirements is split
before it becomes one large spec and one large PR, so a question about one part does not hold up
the others.

## Who it is for

- **The owner of each project that uses the harness**, who raises requirements and approves specs.
- **The product owner** (team role), who turns them into issues and specs.

## Out of scope

- A whole requirements document, which has its own step (spec 015).
- Splitting issues that already exist, unless they reach the spec step (AC6, AC7).

## Journeys

1. **Several requirements in one line.** The owner writes "the app should do X, also have Y, and
   we need to update Z". Before its first question the product owner says it sees three
   requirements and proposes one issue each, in order and with dependencies. The owner merges two
   and agrees. Each issue then gets its own spec.
2. **A spec that would grow too large.** At the spec step the product owner sees that an issue
   would need more than 12 criteria, and proposes a split in its question round.

## Assumptions

- A "capability page" is one page of the project's product pages, one per capability.

## Acceptance criteria

- **AC1** When the owner's line holds more than one separate requirement, the product owner names
  each one before its first question. (issue #83 decision 6)
- **AC2** The product owner proposes one issue for each separate requirement, in order and with its
  dependencies. (issue #83 decision 6)
- **AC3** A requirement counts as separate when it could ship alone and still be useful; parts that
  only make sense together are proposed as one issue, and the product owner says why. (issue #83
  decision 6)
- **AC4** Before saying yes, the owner can merge, split or drop the proposed issues. (issue #83
  decision 6, spec 015 AC11)
- **AC5** No issue is created before the owner's yes. (issue #83 decision 6, spec 005 AC7)
- **AC6** When an issue at the spec step would need more than 12 criteria, or would touch more than
  one capability page, the product owner proposes a split in its question round instead of
  writing the spec. (issue #83 decision 5)
- **AC7** When an issue at the spec step still holds more than one independent goal, the product
  owner proposes a split in its question round instead of writing the spec. (issue #83 decision 6)
- **AC8** When the owner keeps a large or mixed issue whole, the spec says so and why. (issue #83
  decision 5)

## Decisions

- Owner, 2026-12-17, project thread: the six rule changes of issue #83 agreed; 12 criteria as the
  split point was proposed by Claude as a starting number.
- Builds on spec 005 (the interview) and spec 015 AC9 (more than 15 proposed issues from a
  document are split). Replaces no criterion.
