# Plan 073: The interview on GitHub asks its questions together

Technical plan for `specs/073-the-interview-asks-its-questions-together.md` (#293).

## The problem

On GitHub, each question of the interview is its own team run. On issue #214, six questions took
seven runs, about $1.95 and 25 minutes, and the owner took every recommendation. The cost is not in
the questions but in the round trips: each answer wakes the team, which reads the whole issue again
to write one more question.

## How it works

The interview on GitHub is not code that decides what to ask. The product owner is a model, told
what to do by `skills/issue/SKILL.md` ("Comment mode"). Each approver comment starts one run; the run
reads the issue and either posts one comment or writes the draft. So the whole change is in what
that one comment may hold, and in how the next run reads the reply to it.

```mermaid
flowchart TD
  A[Run starts: label or approver comment] --> R[Read issue, earlier questions, replies]
  R --> E{Approver said that is enough,<br/>or nothing left to ask?}
  E -- yes --> D[Write the draft file;<br/>unanswered questions go under open decisions]
  E -- no --> M[Match each number in the reply<br/>to a question asked earlier]
  M --> U[Unanswered, unclear: keep for asking again]
  M --> N[Answered: now settled]
  U --> Q[Questions to post = asked again<br/>+ every question whose parents are settled]
  N --> Q
  Q --> L[First 8, numbered, each with recommended answer and reason;<br/>example line at the end]
  L --> P[One comment, then stop]
```

1. The first run posts the opening (duplicates, what is known, number of decisions to settle) and the
   questions that depend on nothing else, up to 8.
2. The owner replies once with numbers: `1 yes, 2 b, 3 yes`.
3. The next run reads that reply against the numbered questions. It keeps a question's number when
   it asks it again; new questions continue the numbering.
4. A question that depends on another waits until that one is answered, then goes out with every other
   question that is by then free to ask. Repeat until nothing is left, or the owner says enough.

## Approaches

**A. Change the product owner's instructions and pin them with tests (chosen).** Edit comment mode in
the issue skill and the rule and agent text that say "one at a time", the setup guide and the system
pages. For: it is the only place the behaviour lives today, no new code, the same form the spec step
already uses (numbered questions, example line, answer by number). Against: a model follows
instructions, so tests can pin that the instructions are there, not that every live run obeys them. The
owner's first real interview on GitHub is the check, as it was for spec 005 and 026.

**B. A questions file the run writes, posted and parsed by the harness.** This is how the spec step does
it (`core/questions.py`): the run hands over JSON, the harness validates, posts the numbered comment and
reads the reply. For: format checked by code, a reply could be matched to questions without a model.
Against: the interview reads free comments and decides what to ask next with its own judgment; a parser
would have to judge "unclear" answers (`5 maybe`) too, or ask again more than needed. It adds a module,
an answer parser and a second comment format to keep, for a saving of one prompt edit.

**C. Keep one question per comment, but let the next run start without re-reading.** It cuts the
cost of a run but not the owner's round trips, which the issue names as the problem.

## The choice

A. What it gives up: the format of a question comment is not checked by code. If runs on real issues
drift (for example a 9th question, or no example line), B is the next step, and A's spec and
tests do not need to change, since both promise the same comment. That is the one future change that
could make this design need rework, and it is cheap: the instructions would move into a harness
check on a questions file, as the spec step already has.

## Design

- One place holds the interview's comment form: `skills/issue/SKILL.md`, Comment mode. The rule and the
  agent say "one question at a time" for the terminal; they get "in the terminal" and, for GitHub, "all
  independent questions together".
- Numbering: a question keeps its number when asked again; a new one takes the next unused number
  (same rule as `core/questions.next_number` for the spec step, so the owner meets one rule).
- The short Q&A already asks a few at a time; it only gets the same numbered form (AC9).
- The terminal steps of the skill (step 7) are not touched (AC10).

## What could break it

- A model puts more than 8 questions in a comment, or a dependent one. Likely over many runs, known
  from every prompt-only rule here. Handled by the owner's check on real runs; if it happens twice,
  option B.
- An owner answers in free words ("go with all your suggestions"). Not an error: the skill says to
  take a clear statement that covers every question as answering them all. Spec AC4 asks again only
  for no answer or one that is none of the choices.

## Promises

1. A first comment holds every free question, up to 8, numbered, each with a recommended answer and
   reason, and ends with an example line.
2. The next run reads one reply as the answer to all of them, posts nothing in between.
3. It asks again only what was missing or unclear, under the same number, and says so for a number
   that matches no question.
4. Dependent questions wait; opened ones come together with the rest, numbered on.
5. More than 8 free questions go in two comments.
6. "That is enough" ends it with the unanswered ones listed as open decisions.
7. The short form uses the same numbered form; the terminal is unchanged.
8. The question count counts each asking.
9. The product page, setup guide, rule, agent and system page say it.

## Tests

The existing pattern (`tests/test_requirement_interview.py`) reads the real files and looks for the
instruction in them. New file `tests/test_interview_batched.py`:

- AC1, Promise 1: comment mode says the first comment holds every independent question, up to 8,
  numbered with recommended answer and reason.
- AC2: comment mode requires an example answer line.
- AC3, AC4, AC5: comment mode says one reply answers all, nothing is posted between, an unanswered or
  unclear question is asked again under its number, an unknown number is said to be left out.
- AC6, AC7: dependent questions wait; opened ones come together and numbered on; the rest after 8.
- AC8: "that is enough" ends it and lists unanswered questions.
- AC9, AC10: short form numbered; the terminal steps still say "one question at a time and wait".
- AC11: the count counts every asking.
- AC12: the product page, setup guide and system page say it.

Behaviour that depends on the model (AC1 to AC8 in a live run) is checked once by the owner on a real
interview on GitHub, as for spec 026.

## Contract

No change to the draft file, markers, commands or run records.

## Changes

- `skills/issue/SKILL.md`: comment mode, and a note in step 2 for `--short`.
- `rules/roles/product-owner.md` and `agents/product-owner.md`: "one at a time" is for the terminal.
- `docs/setup-guide.md`, `docs/system/technical-design.md`, `docs/product/intake-and-spec.md`.
- `tests/test_interview_batched.py`.
- No new module, layer, dependency or ADR.

## Checks

None beyond the spec's.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered (no code changes).
