# 081: A plan the owner approves from one page, and a builder can follow

- **Status:** approved (owner, 1 Jan 2027)
- **Owner:** Claude-generated
- **Phase:** v0.4.0 (milestone 3 on GitHub, issue #361, part 2 of 3, first of its two specs)
- **Technical plan:** `docs/plans/081-a-plan-the-owner-approves-from-one-page.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #361 and the owner's answers of 1 Jan 2027 in the project thread. The second
  spec of part 2 holds the design rules, the rules of each technology and how a correction becomes
  a rule. Changes spec 062 AC1 and AC5 and spec 012 AC4, and adds to spec 012 AC2, spec 062 AC8 and
  spec 071 AC2.

## Goal

The owner approves a plan by reading one short page, and whoever builds it has no design choice
left to make.

## Words this spec adds

- **Owner's page:** the first part of a plan, written for the owner, of at most 400 words.
- **Build sheet:** everything in a plan after the owner's page, written for whoever builds.
- **Costly choice:** a choice that is expensive to change later, or that changes what the owner
  sees, risks or pays.
- **Small change:** one whose spec says "Plan review: not needed".

## Out of scope

- The design rules, the rules of each technology, what the challenge checks against them and how
  a correction becomes a rule (the second spec of part 2).
- The builder reporting a gap in the plan instead of guessing (part 3 of issue #361).
- Trials that need a password, cost money or change something outside the step's own machine
  (owner, 1 Jan 2027).
- Rewriting approved plans.

## Journeys

1. The plan step reads what exists, walks the change through, and tries what it can safely try.
2. It meets a costly choice and asks the owner at once. The owner answers by number.
3. The owner reads the owner's page, and approves or comments. The rest is there for whoever
   builds, and for an owner who wants to look.

## Assumptions

- 400 words is about one screen and a half, enough for the problem, how it works and what it
  costs. Not measured on real plans.
- Not tried: whether the plan step is able to run trial code on its own machine today. If it
  cannot, the technical plan has to make that possible, or the owner is asked again.

## Acceptance criteria

- **AC1** A plan starts with the owner's page, headed "For the owner", and the build sheet follows
  under "Build sheet". The page says, each under its own heading: "The problem" with one example,
  "How it will work", "What you see, risk and pay", "Choices" and "Not tried"; one with nothing to
  say reads "None" with the reason. The build sheet holds "How it works" with its diagram,
  "Approaches" with their four points, "The choice", "Design", "What could break it", "Reuse",
  "Walkthrough of one case", "Parts", the promises, the changes and the tests. (issue #361, plan
  lines 4 and 5; changes spec 062 AC1)
- **AC2** A plan whose owner's page has more than 400 words does not count, as in spec 062 AC8, and
  the message gives the number and the limit. Words are what is between spaces on the page,
  headings included; the list of accepted and proposed risks is not counted. (owner, 1 Jan 2027)
- **AC3** A costly choice is asked as a numbered question before the plan is finished, and the
  owner's page then states the answer. No plan approval counts while one is unanswered. Other
  choices are stated on the page with their reason. (issue #361, plan line 4; merging answers
  nothing)
- **AC4** The plan challenge raises a blocking finding for a costly choice that the plan makes
  without having asked it, or that the owner's page does not state. Not testable by a scenario:
  whether a choice is costly is a judgement. (owner, 1 Jan 2027)
- **AC5** The build sheet names what already exists that the change reuses, and for each new thing
  that is like an existing one, why the existing one is not used. (issue #361, plan line 1)
- **AC6** The build sheet follows one real example and one failure from start to finish. (issue
  #361, plan line 2)
- **AC7** The build sheet says for each part, class and interface the change adds or alters its one
  job, what it must not do, what it passes on, and where differences, such as between operating
  systems, are handled. (issue #361, plan lines 3 and 7)
- **AC8** What a plan relies on and has not been proven is tried on the step's own machine when
  that needs no password, costs nothing and changes nothing elsewhere. The plan says what was tried
  and what came out, and no trial code reaches the PR. Not testable by a scenario: only a reader
  can tell what a plan relies on. (issue #361, plan line 4; owner, 1 Jan 2027; changes spec 012
  AC4)
- **AC9** What is not tried is asked as a numbered question when being wrong about it would mean a
  costly choice, and is otherwise listed under "Not tried" with what happens if it is wrong. Not
  testable by a scenario: it is the same judgement as AC8. (issue #361, plan line 4)
- **AC10** A plan that misses a heading of AC1, or has one empty, does not count, as in spec 062
  AC8, and one message names every missing part and a word count over the limit together. (failure
  case)
- **AC11** A plan for a small change has the owner's page, and in the build sheet only "The
  choice", "Reuse", the promises, the changes and the tests. It gets no plan challenge, as today.
  (edge case; changes spec 062 AC5)
- **AC12** The rules that work run by hand with Claude reads say what AC1, AC3 and AC5 to AC9 ask
  of a plan. Not testable by a scenario: it is wording in the project's rules. (issue #361, all
  steps, line 3)
- **AC13** A plan approved before this release stays approved. A plan revised after it follows this
  spec. (failure case; spec 062 AC10)

## Decisions

- Owner, 1 Jan 2027: the plan step has two specs, this one and the design rules.
- Owner, 1 Jan 2027: the owner reads and approves the short part only, and the challenge guards
  against a choice hidden in the rest.
- Owner, 1 Jan 2027: the team tries only what is free and safe.
- Owner, 1 Jan 2027: the short part is a new first page of at most 400 words, which the harness
  enforces; the approaches and the design move below it.
- The list of accepted and proposed risks of spec 071 AC2 is on the owner's page, because approving
  the plan accepts them. "Redesigned parts" of spec 075 AC6 stays in the build sheet.
- As today (spec 068 AC1 and AC2), any change to the plan's text needs a new approval, also one
  below the owner's page.
- 13 criteria: kept whole, because they describe one document and split no further.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Run the plan step on an approved spec that adds an export | The plan opens with "For the owner" and its five headings, then "Build sheet" with its headings |
| AC2 | Post a plan whose owner's page has 450 words; another with exactly 400 | "The plan does not count. The owner's page has 450 words and the limit is 400. Shorten it and comment `/run-next`." The one with 400 counts |
| AC3 | Plan a change that could use one of two databases, then comment `/approve-plan` before answering | A numbered question, and the reply "This approval does not count: question 1 is still open. Answer it with `/run-next`, then approve again." |
| AC4 | A reader takes a plan that adds a paid outside service only in the build sheet | The challenge holds a blocking finding that names that choice |
| AC5 | Plan a second export format where one export exists | "Reuse" names what is reused, and why anything similar is written new |
| AC6 | Run the plan step on an export of reports | "Walkthrough of one case" follows an export of three reports, and one that fails halfway, to the end |
| AC7 | Plan a change that runs on Windows and Linux | Each new class and interface has its job, limits and what it passes on, and one named place handles the difference |
| AC8 | A reader takes a plan that relies on an outside library | It says what was tried and what came out, and the PR holds no trial code |
| AC9 | A reader takes a plan that relies on a paid service | A numbered question, or a "Not tried" line saying what happens if it is wrong |
| AC10 | Post a plan with no "Reuse", an empty "Parts" and a 450 word page | "The plan does not count. Missing: Reuse, Parts. The owner's page has 450 words and the limit is 400. Fix all and comment `/run-next`." |
| AC11 | Run the plan step on a spec marked "Plan review: not needed" | The owner's page, then the five items of AC11, and no challenge |
| AC12 | A reader opens the rules that hand-run work reads | They hold the two parts of a plan, asking costly choices, reuse, the walked cases, the parts and "Not tried" |
| AC13 | Upgrade a project with an approved plan, then revise that plan | The tests step runs with no new approval; the revised plan opens with "For the owner" |
