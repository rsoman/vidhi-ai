# 061: Every issue can be read by someone who saw none of the discussion

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #241)
- **Technical plan:** `docs/plans/061-every-issue-can-be-read-by-a-new-reader.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #241, and the owner's answers of 2026-12-24.

## Goal

The owner can read any issue the team wrote and judge it without having seen the discussion behind
it.

## Out of scope

- Issues a person writes by hand.
- The architecture review's report, which keeps its own format. Issues raised from it follow this
  spec.
- How plans and walkthroughs are written (spec 062).

## Journeys

1. **Interview.** The owner answers the product owner's questions, in the terminal or in comments.
   The draft shown has the same parts in the same order every time.
2. **Issue created by the harness.** The owner puts off a finding or raises one from a report. The
   new issue has the same parts.

## Assumptions

- "Reads on one screen" means at most 300 words before the technical notes, not counting the
  decisions lists.

## Acceptance criteria

- **AC1** Every issue the team or the harness creates has these parts in this order: a title in
  everyday words, "In short" (at most two sentences), "What happens today" (one concrete example),
  "Why it matters", "What should happen", "Done when", "Not included" (only when something is left
  out) and "Technical notes" last. (issue #241)
- **AC2** This holds for issues from the interview in the terminal and on GitHub, for a finding put
  off into an issue, and for an issue raised from an architecture review. (issue #241)
- **AC3** An issue from an interview also keeps its decisions and its open decisions and
  assumptions, after "Not included" and before "Technical notes". (spec 005 AC5, AC7)
- **AC4** The harness does not create or show a draft that misses a part, has a part empty, has the
  parts in another order, or has more than 300 words before "Technical notes" outside the decisions
  lists. It names every problem at once, and the product owner writes the draft again. (owner,
  2026-12-24: the harness rejects)
- **AC5** When the second draft is still rejected on GitHub, the owner gets one comment that names
  the problems and how to try again, and nothing is created. (failure case; spec 059)
- **AC6** The product owner explains each term the first time it is used, puts the example before
  the general statement, and never refers to a discussion without saying what was said. (issue #241)
- **AC7** A new project's bug and feature forms offer these parts. A project that already has forms
  is told which release changed them. (issue #241; spec 003)
- **AC8** Issues that already exist are not changed, and a finding can still be put off or raised
  from a report made before this release. (failure case)

## Decisions

- The harness rejects a draft with missing parts; whether the words are clear is judged by people
  (owner, 2026-12-24).

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Finish an interview | The draft has the parts in order |
| AC2 | Run an interview each way, put off a finding, raise one from a report | Each new issue has the parts |
| AC3 | Finish an interview with one open decision | Both lists come before "Technical notes" |
| AC4 | Let the stand-in write a draft without "Why it matters" and with 301 words | `The draft is not ready: "Why it matters" is missing; 301 words before "Technical notes", at most 300.` |
| AC5 | Let the stand-in do the same twice on GitHub | `The draft was not shown: "Why it matters" is missing. Comment again to have it rewritten.` No new issue |
| AC6 | Read the product owner's instructions | The three rules are there |
| AC7 | Set up a new project; run the health check in an old one | The forms have the parts; the release notes name the change |
| AC8 | Put off a finding on an old report | The issue is created, with the parts |
