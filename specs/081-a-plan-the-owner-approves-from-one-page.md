# 081: A plan the owner approves from one page, and a builder can follow

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.4.0 (milestone 3 on GitHub, issue #361, part 2 of 3, first of its two specs)
- **Technical plan:** `docs/plans/081-a-plan-the-owner-approves-from-one-page.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #361 and the owner's answers of 1 Jan 2027 in the project thread. The second
  spec of part 2 holds the design rules, the rules of each technology and how a correction becomes
  a rule. Changes spec 062 AC1, and adds to spec 012 AC2 and spec 062 AC8.

## Goal

The owner approves a plan by reading one short page, and whoever builds it has no design choice
left to make.

## Words this spec adds

- **Owner's page:** the first part of a plan, written for the owner, of at most 400 words.
- **Build sheet:** everything in a plan after the owner's page, written for whoever builds.
- **Costly choice:** a choice that is expensive to change later, or that changes what the owner
  sees, risks or pays.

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

- **AC1** A plan starts with the owner's page: what is wrong today with one example, how the
  change will work, what the owner will see, risk and pay, each choice made for the owner with
  its reason, and what was not tried. The build sheet follows it. This changes the order of spec
  062 AC1; the parts that spec names move into the build sheet. (issue #361, plan line 5)
- **AC2** A plan whose owner's page has more than 400 words does not count, and the message says
  how many words it has and the limit. (owner, 1 Jan 2027: short)
- **AC3** The plan challenge raises a blocking finding when the build sheet holds a costly choice
  that the owner's page does not say. (owner, 1 Jan 2027: the owner approves the short part only)
- **AC4** The build sheet says what already exists that the change reuses, and for each new thing
  that is like an existing one, why the existing one is not used. (issue #361, plan line 1)
- **AC5** The build sheet walks one real example and one failure from start to finish. (issue
  #361, plan line 2)
- **AC6** The build sheet says for each part what it does, what it must not do and what it passes
  on. (issue #361, plan line 3)
- **AC7** The build sheet names each class and interface the change adds or alters, with its one
  job, and says where differences, such as between operating systems, are handled. (issue #361,
  plan line 7)
- **AC8** The plan step asks a costly choice as a numbered question as soon as it meets it, and
  the owner is not asked to approve a plan while one is unanswered. (issue #361, plan line 4)
- **AC9** What a plan relies on and has not been proven is tried on the step's own machine when
  that needs no password, costs nothing and changes nothing elsewhere, and the plan says what was
  tried and what came out. Anything else is asked, or listed as "Not tried:" with what happens if
  it is wrong. Not testable by a scenario: only a reader can tell what a plan relies on. (issue
  #361, plan line 4; owner, 1 Jan 2027)
- **AC10** A plan that misses a part named in AC1 or AC4 to AC7, or has one empty, does not
  count, and one message names every missing part. (failure case; adds to spec 062 AC8)
- **AC11** A plan for a small change has the owner's page, and in the build sheet only what it
  changes, reuses and tests. (edge case; spec 062 AC5)
- **AC12** A plan approved before this release stays approved. A plan revised after it follows
  this spec. (failure case; spec 062 AC10)

## Decisions

- Owner, 1 Jan 2027: the plan step has two specs, this one and the design rules.
- Owner, 1 Jan 2027: the owner reads and approves the short part only, and the challenge guards
  against a choice hidden in the rest.
- Owner, 1 Jan 2027: the team tries only what is free and safe.
- Owner, 1 Jan 2027: the short part is a new first page of at most 400 words, which the harness
  enforces; the approaches and the design move below it.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Run the plan step on an approved spec | The plan opens with "For the owner", holding the five things, then "Build sheet" |
| AC2 | Post a plan whose owner's page has 450 words | The step is not finished: "The owner's page has 450 words. The limit is 400. Shorten it and run the step again." |
| AC3 | Write a plan that adds a paid outside service only in the build sheet | A blocking finding: "This choice is missing from the owner's page." |
| AC4 | Plan a second export format where one export exists | The build sheet names what is reused, and why anything similar is written new |
| AC5 | Run the plan step on an export of reports | The build sheet follows one export of three reports, and one that fails halfway, to the end |
| AC6 | Read the parts of that plan | Each says what it does, must not do and passes on |
| AC7 | Plan a change that runs on Windows and Linux | Each class and interface has one job, and one named place handles the difference |
| AC8 | Plan a change that could use one of two databases | A numbered question before the plan is finished, and no request to approve until it is answered |
| AC9 | A reader takes a plan that relies on an outside library | It says what was tried and the result, or "Not tried: <what>. If wrong, <what happens>." |
| AC10 | Post a plan with no walked failure and an empty reuse part | The step is not finished, and one message names both |
| AC11 | Run the plan step on a spec marked "Plan review: not needed" | The owner's page, then only changes, reuse and tests |
| AC12 | Upgrade a project with an approved plan | The tests step runs with no new approval |
