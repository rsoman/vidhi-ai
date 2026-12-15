# 005: Requirement interview and cross-spec check

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari moves onto the harness)
- **Technical plan:** `docs/plans/005-requirement-interview-and-cross-spec-check.md` (written after
  the ACs are approved)
- **Source:** issue #22, spec 002 AC1 and AC4, ADR 0002 (owner time is the scarcest resource).

## Goal

Acceptance criteria are written from a full shared understanding of the requirement, not from a
one-line ask. When the owner raises a requirement, the product owner interviews them until no
decision is left open. When it turns an issue into a spec, it checks the new requirement against
every existing spec, names overlaps, contradictions and blind spots, and offers possible
enhancements as questions, never folding them in without the owner's answer.

## Who it is for

- **The owner**, who raises requirements and approves ACs, and whose time is limited (10 to 15
  hours a week, spec 002).
- **The engineer and reviewers downstream**, who build and check against the ACs and pay for every
  gap the spec leaves.

## Out of scope

- Questions while drafting the spec in a live conversation: writing the spec runs without the owner
  present and can only post questions and stop (spec 002 AC4). The deep interview happens when the
  issue is raised.
- Checking the requirement against the code. The product owner works from specs, product pages,
  decision records and design records; the code is the engineer's.
- Rewriting existing specs. Where a new requirement changes an approved AC, the new spec says so and
  the owner approves it; older specs are not edited.
- Prototyping screens during the interview: that is the design step's work (issues #23 and #17).

## Journeys

1. **Raise a requirement.** The owner types a rough line. The product owner names possible
   duplicates, then says what it already found in the project and how many open decisions it sees.
   It asks one question at a time, each with a recommended answer and a one-line reason, in an order
   where no question depends on one not yet answered. It keeps going until nothing is open or the
   owner says that is enough. It then shows the understanding it reached and the draft issue, and
   creates the issue once the owner agrees.
2. **Keep it short when that is enough.** For a small or obvious requirement, the owner asks for the
   short Q&A instead, and gets the v0.1.0 behaviour.
3. **Check against what exists.** When the issue becomes a spec, the product owner compares it with
   every spec and product page. It posts, in one round, questions about contradictions, blind spots
   and possible enhancements, each with a recommendation, and stops. With the answers, it writes the
   spec, citing them, and shows in the spec PR what it compared and what it found.

## Assumptions

- Answers given in the interview are recorded in the issue, so the spec can cite them as sources and
  nothing has to be asked twice.
- The model for the interview is Matt Pocock's "grill-me" skill, read second-hand from its author's
  page (https://aihero.dev/skills-grill-me, read 2026-12-15): it walks every open branch of the
  idea, asks only questions whose prerequisites are answered, stops when no branch is left, and
  suggests a prototype for questions that need something to react to. Its source was not read.

## Acceptance criteria

Sources: issue #22, spec 002 AC1 and AC4, ADR 0002, the page named in Assumptions. Questions for
the owner are marked **Owner decision** with the recommended answer written into the AC.

### The interview, when an issue is raised

- **AC1** Before its first question, the product owner reads the project's specs, product pages,
  decision records and open issues, names possible duplicates, says in a few lines what it already
  knows about the requirement, and says how many open decisions it sees. (issue #22 gap 1, spec 002
  AC1)
- **AC2** It asks one question at a time. Each has a recommended answer and a one-line reason. It
  never asks what the owner's line, an earlier answer or the project's documents already answer.
  (issue #22 gap 1, spec 002 AC4)
- **AC3** It asks a question only when everything that question depends on is already answered, so
  the owner is never asked to decide something built on an unanswered choice. (grill-me model)
- **AC4** The interview covers who the requirement is for and why, what they do and see, what must
  not happen, failures and edge cases, what is out of scope, and how the owner will know it works,
  as far as each applies. (issue #22 gap 1, spec 002 AC3)
- **AC5** The interview ends when no decision is left open, or earlier when the owner says that is
  enough. Then the product owner lists every decision still open and every assumption it will make,
  and these go into the issue as open questions and assumptions. (issue #22, edge case)
- **AC6** A question that needs something to look at to be answered, such as how a screen should
  feel, is not asked in words. The product owner records it as a decision for the design step
  instead. (grill-me model)
- **AC7** Before the draft issue, the product owner shows the understanding it reached: each
  decision with the owner's answer. The created issue holds that list, so the spec can cite each
  answer. Nothing is created until the owner accepts the shown draft. (spec 002 AC1)
- **AC8** **Owner decision.** The deep interview is the default. The owner can ask for the short Q&A
  when starting, and then gets a few questions at a time as in v0.1.0. (issue #22 trade-off: deeper
  interviews cost owner time)

### The cross-spec check, when an issue becomes a spec

- **AC9** Before writing a spec, the product owner compares the requirement with every existing spec
  and product page, and names each overlap (behaviour another spec already covers) and each
  contradiction (an approved AC the requirement would break or reverse), with the spec and AC it
  concerns. (issue #22 gap 2)
- **AC10** A contradiction with an approved AC stops the spec: the product owner asks which should
  hold, with a recommendation, and never changes or overrides an approved AC without the owner's
  answer. An overlap is not restated: the new spec points to the existing AC. (issue #22 gap 2,
  spec 002 AC4)
- **AC11** It lists blind spots, cases the issue does not cover (bad input, missing access, another
  user's data, failure upstream, empty, longest, repeats, boundaries), as questions with a
  recommended answer. (issue #22 gap 3, spec 002 AC3)
- **AC12** It offers at most three enhancements beyond the original ask, each as an optional
  question with a recommendation and its cost to the owner. An enhancement becomes an AC only when
  the owner says yes; one left unanswered or declined goes into the spec's out of scope as offered
  and not taken. (issue #22 gap 3)
- **AC13** Contradictions, blind spots and enhancements go out in one round of numbered questions,
  together with the gaps spec 002 AC4 already asks about. A second round happens only when the
  answers open new gaps. (spec 002 AC4)
- **AC14** Every spec PR shows what was compared (which specs and product pages) and what was found:
  overlaps, contradictions, and enhancements offered with the owner's answer. "Nothing found" is
  said, not left out. (issue #22, so the owner can see the check was done)
- **AC15** When the owner's answer changes an approved AC, the new spec names the AC it replaces,
  and the product page keeps the old wording in its history. (knowledge base practice, spec 002
  AC40)
- **AC16** A project with no specs yet gets the check too: the spec PR says there was nothing to
  compare. (edge case)

### Changes to spec 002

- **AC17** This spec replaces spec 002 AC1's "short Q&A" with the interview in AC1 to AC8, and adds
  AC9 to AC16 to spec 002 AC4. Spec 002 AC2, AC3 and AC5 are unchanged. (issue #22)

## Decisions

- Issue #22 (owner, 2026-12-14): the interview goes in issue intake, where the owner is present;
  spec writing, which runs without the owner, gets the cross-spec check and can only post questions
  and stop.
- ADR 0002: owner time is the scarcest resource. Hence AC8 (short Q&A on request), AC12 (at most
  three enhancements) and AC13 (one round of questions).
- **Owner decision needed on AC8.** Options: (a) deep interview by default, short Q&A on request
  (recommended, written into AC8); (b) short Q&A by default, deep interview on request; (c) deep
  interview only. Recommended (a): the issue asks for depth, and the short path stays for small
  asks.
- **Owner decision needed on AC12.** Three enhancements is a guess at what is useful without
  padding. Say if you want a different number, or none unless asked.
