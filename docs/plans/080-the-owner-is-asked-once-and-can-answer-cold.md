# Plan 080: The owner is asked up front, in questions that need no memory

Technical plan for `specs/080-the-owner-is-asked-once-and-can-answer-cold.md`.

**For you (you can stop after this part).** Every numbered question is written by one piece of code
from separate fields: the question, the recommendation, the problem, an example and the choices. A
question with a field missing is not posted. The spec checks are instructions to the team, which QA
reviews. One choice is yours: whether every hand-run Claude session in a project is given a short
version of these rules (recommended: yes, about 300 tokens a session). The plan is written for yes.
Everything from "Promises" down is the build sheet.

## The problem

A question holds a line of text, a recommendation and a short reason. Example: "What is the limit?
a) 10 b) 20, Recommended: `b`". After two weeks the owner does not know which ticket this is, what
the limit is for, or what 20 would cost.

There are also three writers of questions (plain questions, challenged design choices, and a
problem in part of a plan), plus the interview, where the model writes the comment itself. One new
rule for questions has to be made four times.

## How it works

```mermaid
flowchart TD
    T[team hands over fields] --> V{all parts there?}
    V -- no --> N[nothing posted, every gap named]
    V -- yes --> R[one writer lays out the comment]
    R --> C[visible text, and the same data in a hidden line]
    C --> A[owner answers by number]
    A --> S[answered ones struck out, open ones written again from the data]
```

**One example.** The spec step wants to ask about an export limit. It hands over the question, the
recommendation `b`, the problem, "For example, a teacher exports a year of lessons", and choices a)
and b), each with what the owner gets and what it costs. The harness adds the top: how many answers
are needed and where the ticket stands, taken from the issue's title and the step that asks. The
owner reads:

> 1 answer needed. The line at the end takes every recommendation.
> **Where we are:** "Export reports". After your answer the team writes the spec and asks you to
> approve it.
> **1. How many reports can be exported at once?** Recommended: `b`, it fits one file.
> The problem: ... For example: ...
> a) 10: you get ... It costs ...
> b) 20: you get ... It costs ...
> Example: `/run-next` 1 b

**One failure.** The second question has no example and its choice b has no cost. Nothing is posted,
and the team reads both gaps in one message and asks again.

## Approaches

**A. Keep the comment text as the only record and read more of it back.**
- What you get: the smallest change.
- What it adds: more text patterns.
- What can go wrong: a line in a problem that starts with a number is taken for a question, and
  choices are already copied back by pattern today.
- When this recommendation would be wrong: if a question stayed two lines long, A would be enough.

**B. Keep the question's data in a hidden line and write the visible text from it (chosen).**
- What you get: one writer for every step, and a question that can be checked and repeated exactly.
- What it adds: a small record format, and the old reading is kept for comments already on GitHub.
- What can go wrong: a comment a person edited by hand no longer matches its data.
- When this recommendation would be wrong: if the owner is meant to edit questions in place.

**C. Let the model write the comment and only instruct it.**
- What you get: almost no code.
- What it adds: longer instructions.
- What can go wrong: parts are left out and nothing notices. AC10 cannot be met.
- When this recommendation would be wrong: if a missing part did not matter.

## The choice

B. It costs more code than A and removes the whole kind of problem: nothing reads meaning back out
of prose. What is given up: the hidden line makes a comment about twice as long. With 8 questions
that is near 25,000 characters, under GitHub's limit of 65,536.

The spec checks (six angles, asked before the spec, nothing settled by merging) are instructions,
because only a reader can judge them. One part is also enforced by code: the team cannot open a pull
request that closes an issue with an unanswered spec question.

## Design

| Part | Its one job | Must not |
|---|---|---|
| Question data and checks (`core`) | what a question holds, and what is missing | lay out text or call GitHub |
| Question layout (`core`) | the comment the owner reads | decide what is asked |
| Question record (`core`) | the hidden line: write it, read it, read old comments | lay out text |
| Asking (`services`) | post, strike out, ask again; choose labels by step | format text itself |
| Step instructions (skills and rules) | what the team writes and checks | repeat the layout, which code owns |

- **No repetition:** the three writers call one layout function. The packing of data that design
  choices already use moves to the record, and the pattern that copies option blocks back is deleted.
- **Extension:** a new asking step adds one line to a table (what happens after the answers).
- **Patterns:** none. Plain functions and frozen dataclasses, as the Python rules prefer. A class
  for each step would change nothing that is hard to change today.
- **Python rules that shaped this:** data crosses layers as dataclasses, `core` makes no calls, no
  file over 300 lines (hence three `core` modules), at most 5 arguments.

## What could break it

| Change | What breaks | How likely, from | Handled |
|---|---|---|---|
| Open tickets with old questions | they cannot be answered | certain at upgrade | yes, comments without data are read as today |
| The model skips the command in the interview and writes its own comment | that comment has no checked parts | possible, the skill is an instruction | no: a real interview is checked after the build |
| 8 long interview questions in one comment | hard to read on a phone | likely | accepted: spec 073 sets 8; each question opens with its recommendation |
| The model fills the fields with empty words | checks pass, question is useless | possible | no code can judge it: a real run is read after the build |
| A person edits a question comment | the next rewrite drops the edit | unlikely | accepted |
| `harness-questions` is refused inside the interview's role or container | the interview posts nothing | unlikely, not tried | a test runs the command as that role |

## Accepted risks

None.

## Promises

1. Every numbered question of the spec step, the plan step (also design choices and part questions)
   and the interview on GitHub is laid out by one function.
2. A question missing the problem, the example, or for any choice what is got or what it costs, is
   not posted, and every gap in every question is reported together.
3. The top of the comment is written by the harness: the number of answers, then once where the
   ticket stands, from the title and the step.
4. An answered question is struck out, and an open one is written again with all its parts and the
   same number.
5. Comments asked before this change can still be answered and struck out.
6. The interview uses the same command, with no state line, no `ai:needs-human` label and no
   `/run-next` in its example line.
7. The team cannot open a pull request that closes an issue with an open spec question.
8. The spec step lists what the issue asks and the six angles in the PR, and QA blocks a spec PR
   that lacks them or leaves a choice to merging.
9. A hand-run session in a project with the harness is shown the short rules at its start.
10. The product pages, system pages and changelog change with the code.

## Contract

`harness-questions ask <issue or PR> --step spec|plan|interview`, on standard input a list, or
`{"questions": [...], "details": "..."}` for text shown last. One question:

| Field | Holds | Needed |
|---|---|---|
| `question` | the question | always |
| `recommended` | one of the answers, at most 40 characters | always |
| `why` | one short reason | no |
| `problem` | the problem in plain words | always |
| `example` | one example of it | always |
| `choices` | two or more of `answer`, `get`, `cost` | for a plain question |
| `options` | design choices with `name`, `get`, `adds`, `risk`, `wrong` (unchanged) | instead of `choices`, plan step only |

A design choice already says what is got and what it costs (`adds`, `risk`), and is still challenged
before it is asked. A part question takes its problem from the finding's plain words, whose
`what_happens` holds the example.

## Changes

Order of work. Each step starts with its failing tests.

1. `core/questions.py`: `Question` gains `problem`, `example`, `choices`, `answered`; the checks
   return every gap. "Recommends a letter but has no options" is replaced by "the recommendation is
   one of the answers".
2. New `core/question_record.py`: the hidden line `harness-asked` (packed data), reading it, and
   the present patterns for comments without it. `core/choices.py` uses its packing.
3. New `core/question_text.py`: the whole comment and one question's section, with the table of
   "what happens after your answers" per step (spec, plan, interview).
4. `services/questions.py`: reads the title with `issue()` (the type becomes `IssueReader`), takes
   the `interview` step, strikes out by rewriting the section and the data.
   `services/choices.py` and `services/parts.py` use the same layout. `with_options` is deleted.
5. `core/constants` or `core/questions`: `ASKING_STEPS` gains `interview`. It stays out of the
   question counts, so the interview is not counted twice.
6. `services/team_github.py` `open_pull`: refuses with "Question <n> on issue <m> is still open."
   for the issue the description closes (the one closing-line rule of spec 069).
7. `skills/spec`: the six angles replace the blind spot list; the new fields; two PR sections,
   "What the issue asks" and "Six angles"; check what is relied on or write "Not tried:".
   `skills/spec-review`: the blocking findings of AC4. `skills/issue`: comment mode uses the
   command; the terminal says where the ticket stands first. `skills/plan`: the new fields.
8. `rules/core/writing.md`: a question is understood with nothing else read.
   `rules/roles/product-owner.md`: the six angles, no choice settled by merging.
9. New `rules/hand-run.md` (short), printed by the SessionStart hook in a session with no role, in a
   folder with `.harness/project.toml`; a project can extend it like other rules. vidhi-ai's
   `CLAUDE.md` points to it.
10. `docs/product/` rows SPEC-67 to SPEC-70 marked built after QA, SPEC-16 to history;
    `docs/system/`; `CHANGELOG.md`.

No new dependency and no new architecture decision. The build is likely over 400 changed lines; it
stays in this PR, as you asked.

Existing tests that pin the two-line question, the letter rule or the blind spot list will change.
Each one changed is named in the PR with the criterion that requires it.

## Tests

- AC1, Promise 8: the spec skill asks for the list of what the issue asks (text pinned).
- AC2, Promise 8: the skill names the six angles and "does not apply, because"; the old list is gone.
- AC3, Promise 7: opening a pull request is refused while a spec question is open, allowed after.
- AC4, Promise 8: the spec review skill names the three blocking findings (text pinned).
- AC5: the skill asks for "Not tried:" (text pinned); only a reader can judge the rest.
- AC6, Promise 1: plain, design-choice and part questions come out in the same order of parts.
- AC7, Promise 3: one header for three questions, with the title and the step's sentence.
- AC8: the issue skill asks for the ticket's position first and all parts in each question.
- AC9: the writing rule holds the sentence (text pinned); only a reader can judge a question.
- AC10, Promise 2: two questions with gaps post nothing and report both; each missing part alone.
- AC11, Promise 4: strike out one of two, ask again, the other is unchanged with its number.
- AC12, Promise 9: the hook prints the file with no role in a harness project, nothing elsewhere.
- Promise 5: a comment in today's form is still read, answered and struck out.
- Promise 6: the interview step posts without state line, label or `/run-next`, and counts once.
- Promise 10: the existing page and system page tests.
- Not tried before approval: how well the team fills the fields. Read in the first real spec and
  interview runs, which is a check by hand after the build.

## Non-behavioural criteria

- [ ] Lint, format, types, import rules and tests pass in CI.
- [ ] At least 80% of changed lines covered.
