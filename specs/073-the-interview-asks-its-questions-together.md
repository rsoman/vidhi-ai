# 073: The interview on GitHub asks its questions together

- **Status:** approved (owner, 2026-12-30; built, plan 073)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #293)
- **Technical plan:** `docs/plans/073-the-interview-asks-its-questions-together.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** not needed (a change to what the product owner is told to do; no new part, no
  new data)
- **Source:** issue #293. Amends spec 026 AC2 (the next single question) and the deep interview of
  spec 005 AC2 and spec 019 AC1 on GitHub only.

## Goal

The owner answers the interview on GitHub in one comment instead of coming back after every
question, and the interview costs fewer team runs.

## Out of scope

- The interview in the terminal, which keeps one question at a time (spec 025).
- The spec step's questions, which already come together in one comment.
- Reading the owner's answers by code. The product owner reads them, as it reads every comment of
  the interview today.
- A single reply that takes every recommendation, such as `all yes`. The owner types the numbers.

## Journeys

1. The owner puts the interview label on an issue whose line is a rough idea. The product owner
   comments the duplicates it found, what it knows, and six questions that do not depend on each
   other, each with a recommended answer. The owner replies `1 yes, 2 b, 3 yes, 4 yes, 5 a, 6 no`.
   The product owner shows the decisions and the draft. One reply of the owner, two team runs.
2. The owner answers four of six questions and leaves one out and writes `5 maybe`. The next
   comment asks those two again, with the same numbers, and nothing else.
3. One answer opens a new decision. The next comment asks it, together with every other question
   that had been waiting on an earlier answer.

## Assumptions

- A comment holds at most 8 questions, so that the owner can answer it from a phone.
- Two questions are independent when neither answer can change what the other asks or what it
  recommends.
- A question is answered when the reply gives, for its number, one of the choices it offered or a
  plain yes or no where it was a yes or no question.

## Acceptance criteria

- **AC1** When the interview on GitHub starts, the product owner posts one comment with the
  duplicates it found, what it already knows, the number of open decisions, and every question
  whose answer does not depend on a question not yet answered, up to 8, numbered from 1, each with a
  recommended answer and a one-line reason. (issue #293, what should happen 1; amends spec 026
  AC1)
- **AC2** Each question comment ends with an example answer line that takes every recommendation,
  such as `Example: 1 yes, 2 b, 3 yes`. (issue #293, what should happen 2; the spec step's form)
- **AC3** An approver's one comment that gives answers by number is read as the answer to all those
  questions, and the product owner posts nothing between the questions and that reply. (issue #293,
  done when 2; amends spec 026 AC2)
- **AC4** A question with no answer in the reply, or with an answer that is none of its choices, is
  asked again in the next comment under its own number with its recommended answer, and a question
  that was answered is not asked again. (issue #293, what should happen 2)
- **AC5** An answer in a reply to a number that no question in the interview has is left out, and
  the next comment says so in one line. (edge case)
- **AC6** A question that depends on a question not yet answered is left out of the comment, and a question
  that the answers opened is asked in the next comment, together with every other question then
  open and independent, numbered on from the last number used. (issue #293, what should happen 3,
  done when 3)
- **AC7** When more than 8 independent questions are open, the comment holds the first 8 and the
  rest come in the next comment, after the reply. (edge case; assumption)
- **AC8** When an approver says that is enough, in the reply or in any later comment, the product
  owner asks nothing more and shows the decisions and the draft; a question still unanswered is
  listed under the open decisions and assumptions. (spec 005 AC5, kept)
- **AC9** With the short marker, a comment holds a few questions in the same numbered form with
  the example line. (issue #293, technical notes: `--short` is the shallow form)
- **AC10** The interview in the terminal still asks one question at a time and waits for each
  answer. (non-regression; spec 025 AC1)
- **AC11** The question count in the issue is the number of questions asked in the whole interview,
  each counted every time it is asked. (spec 039; no change in meaning)
- **AC12** The product page and the setup guide say that the interview on GitHub asks its
  questions together and how to answer them. (owner usability; spec 026 AC11)

## Decisions

- Issue #293, from the run records of issue #214: six questions asked one by one took seven runs,
  about $1.95 and 25 minutes, and every answer took the recommendation.
- Not changed: the label, the create command, the approvers and the run records of spec 026.
- One page, Intake and spec. The wording of SPEC-51 and SPEC-63 (one question per comment) is
  replaced when the page is marked built.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Label an issue whose line leaves six independent decisions open | One comment with the duplicates, what is known, "6 open decisions" and questions 1 to 6, each with "Recommended: `x`, reason" |
| AC2 | Read the end of that comment | A line `Example: 1 yes, 2 b, 3 yes, 4 yes, 5 a, 6 no` using each recommendation |
| AC3 | Reply `1 yes, 2 b, 3 yes, 4 yes, 5 a, 6 no` | The next team comment is the decisions and the draft; no question came in between |
| AC4 | Reply `1 yes, 2 b, 3 yes, 5 maybe` | The next comment asks 4 and 5 again under those numbers with their recommended answers, and nothing about 1, 2, 3 or 6 |
| AC5 | Reply `1 yes, 9 yes` to a comment with 3 questions | The next comment has the line "Answer 9 matches no question and was left out." and asks 2 and 3 |
| AC6 | Answer so that question 2 opens a new decision, with question 5 waiting on question 1 | The next comment asks the new decision and question 5, numbered after the last used number |
| AC7 | An interview with 11 independent questions to ask | The first comment holds 8, the next comment after the reply holds the other 3 |
| AC8 | Reply `1 yes, that is enough` to a comment with 3 questions | The decisions and the draft are shown; 2 and 3 are under "Open decisions and assumptions" |
| AC9 | Start with `--short` in the issue's body | A comment with a few numbered questions and the example line |
| AC10 | Run `harness-step issue "<line>"` in a terminal | One question, then the session waits |
| AC11 | Finish an interview that asked 6, then 2 again | The count in the run record is 8 |
| AC12 | Read the Intake and spec page and the setup guide | Both say the questions come together, and show the answer form `1 yes, 2 b` |
