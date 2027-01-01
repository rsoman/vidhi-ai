# 080: The owner is asked up front, in questions that need no memory

- **Status:** approved (owner, 1 Jan 2027)
- **Owner:** Claude-generated
- **Phase:** v0.4.0 (milestone 3 on GitHub, issue #361, part 1 of 3)
- **Technical plan:** `docs/plans/080-the-owner-is-asked-once-and-can-answer-cold.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #361 and the owner's answers of 1 Jan 2027 in the project thread. The first of
  three specs of that issue: this one is the spec step and how the owner is asked, the second the
  plan step, the third the build step. Changes spec 005 AC11 (the list of blind spots), and adds to
  what a question holds in spec 005 AC2 and spec 073 AC1.

## Goal

The owner approves a spec that has nothing left to decide, and can answer any question from the
team after weeks away, without remembering anything.

## Words this spec adds

- **Angle:** one of six ways a requirement is looked at while its spec is written.
  - **Who:** who can do it, and who must not.
  - **Input:** what happens when what comes in is empty, wrong, huge or repeated.
  - **State:** what exists already, and what happens when it stops halfway or runs twice.
  - **Surroundings:** where it is used or run, and whether it behaves the same everywhere.
  - **Dependencies:** what it relies on, and what happens when that fails or changes.
  - **Consequences:** what else it affects, what cannot be undone and what it costs.

## Out of scope

- The plan step and the build step (the second and third specs of issue #361).
- Messages that ask the owner to settle a review finding. They keep the order of spec 074 AC3
  (owner, 1 Jan 2027).
- Rules for further technologies (issue #213).
- Removing any review (issue #361, Not included).
- Rewriting approved specs.

## Journeys

1. The owner raises an issue and goes away. The product owner checks what the issue asks from the
   six angles and asks, in one comment, everything that would change what gets built.
2. The owner returns two weeks later, reads the first lines of the comment and knows what is needed,
   what the team recommends and what happens after the answer. Reading on gives the problem, an
   example and the choices.
3. The owner answers. The spec PR shows where each thing the issue asked for ended up, and holds no
   choice still to be made.

## Assumptions

- One line for each angle in a spec PR is enough to show it was looked at. A line for every angle of
  every criterion would be longer than the spec.
- The longer questions cost some more tokens in each question round. Not measured.
- In the terminal the owner is present, so the ticket's position is said once, not with each
  question.

## Acceptance criteria

- **AC1** A spec PR lists each thing its issue asks for, each with the criterion that covers it or
  the out of scope line that says why not. (issue #361, done when: spec, line 1)
- **AC2** A spec PR shows for each of the six angles the criterion or question it led to, or "does
  not apply, because" with the reason. This replaces the list of blind spots of spec 005 AC11.
  (issue #361, done when: spec, line 2)
- **AC3** A choice that would change what gets built, such as new technology or a new outside
  service, is asked as a numbered question, and no spec PR is opened while one is unanswered.
  (issue #361, done when: spec, line 3)
- **AC4** QA raises a blocking finding when a spec PR leaves a choice to be settled by merging it,
  lacks one of the lists of AC1 or AC2, or leaves something the issue asks for in neither. (issue
  #361, merging never answers a choice)
- **AC5** Anything a spec relies on is checked before the spec PR opens, or the spec's assumptions
  name it as "Not tried:" and say what happens if it is wrong. Not testable by a scenario: only a
  reader can tell what a spec relies on. (issue #361, done when: spec, line 4)
- **AC6** Each numbered question of the spec step, the plan step and the interview on GitHub shows,
  in this order: what is asked and the recommended answer, the problem in plain words with one
  example, and each choice with what the owner gets and what it costs. Links and detail come last.
  (issue #361, done when: all steps, line 1; adds to spec 073 AC1)
- **AC7** A comment that asks questions starts with how many answers it needs and that the line at
  its end takes every recommendation, then says where the ticket stands: what it is about in one
  line, and what happens after the answers. It says this once, however many questions it holds.
  (issue #361, done when: all steps, line 1; spec 073 AC2, kept)
- **AC8** In the terminal interview the product owner says where the ticket stands before its first
  question, and each question shows what AC6 lists. (issue #361; adds to spec 005 AC2)
- **AC9** A question refers to nothing the owner must remember: a criterion, finding or earlier
  answer is said in words, and a term not in the glossary is explained. Not testable by a scenario:
  whether words can be understood is a reader's judgement. (owner, 1 Jan 2027)
- **AC10** When the team hands over a question that lacks a part of AC6 or AC7, no question is
  posted, and the message names every missing part of every question together. (failure case)
- **AC11** A question asked again shows all its parts under the same number. (spec 073 AC4;
  issue #361, the owner may have lost the thread)
- **AC12** The rules that work run by hand with Claude reads say what AC1 to AC9 ask of it. Not
  testable by a scenario: it is wording in the project's rules. (issue #361, done when: all steps,
  line 3)

## Decisions

- Owner, 1 Jan 2027: the checks are generic, so that they fit any issue; facts about one project
  stay in that project's rules, and the angle "Surroundings" picks them up.
- Owner, 1 Jan 2027: every question can be answered by someone who has lost the thread, with the
  most important part first.
- Owner, 1 Jan 2027: messages about review findings keep their order.
- Owner, 1 Jan 2027: a correction of a design becomes a rule of that project. That is built by the
  second spec.
- One page, Requirements and specs, and 12 criteria, so the spec stays whole.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Run the spec step on an issue with three "Done when" lines, one of which the owner declined | The PR lists all three: two with their criteria, one with its out of scope line |
| AC2 | Run the spec step on an issue for an export of reports | Six lines in the PR, such as "State: AC4, an export that stops halfway leaves no file." and "Surroundings: does not apply, because it runs only on GitHub." |
| AC3 | Run the spec step on an issue that could be built with or without an outside service | A numbered question comment and no spec PR; after the answer, the PR |
| AC4 | Open a spec PR whose description says "merging approves the recommendation"; another without the Surroundings line | A blocking finding for each: "This choice must be asked before the spec." and "The angle Surroundings is missing." |
| AC5 | A reader takes a spec that relies on an outside service | Its assumptions say it was checked, or "Not tried: <what>. If wrong, <what happens>." |
| AC6 | Hand over a question with two choices | Its lines come in order: the question with "Recommended: `a`", the problem with "For example", then a) and b) each with what is got and what it costs |
| AC7 | Ask three questions on one issue | The comment starts "3 answers needed. The line at the end takes every recommendation.", then one "Where we are:" that names the issue and what comes after the answers, then the questions and the example answer line |
| AC8 | Run `harness-step issue "export reports"` in a terminal | Before question 1 it says where the ticket stands; each question has its recommendation, example and choices |
| AC9 | A reader takes a question comment and nothing else | Every criterion, finding and term in it can be understood |
| AC10 | Hand over two questions, one with no example and one with no cost for choice b | Nothing is posted; "Question 1 has no example. Question 2, choice b has no cost." |
| AC11 | Answer question 1 of two and run the step again | Question 2 comes again with the same number, example and choices |
| AC12 | A reader opens the rules that hand-run work reads | They hold the six angles, the question form and the rule that no choice is settled by merging |
