# 082: A plan follows written design rules, and a correction becomes a rule

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.4.0 (milestone 3 on GitHub, issue #361, part 2 of 3, second of its two specs)
- **Technical plan:** `docs/plans/082-plans-follow-written-design-rules.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #361 and the owner's answers of 1 Jan 2027 in the project thread. Changes
  spec 081 AC1 and adds to spec 001 AC6 and spec 046 AC1 to AC3.

## Goal

A plan is designed by rules the owner can read, the challenge holds it to them, and a correction
the owner makes once is not needed a second time.

## Words this spec adds

- **Design rules:** the written rules about how code is put together, for every project and for
  each technology.
- **Technology:** a language or framework that a project lists in its settings.
- **Design correction:** a comment in which the owner says how something should have been
  designed, in a way that also applies to later work.

## Out of scope

- The builder reporting a gap in the plan instead of guessing, and counting blocking findings
  (part 3 of issue #361).
- Writing rules for further technologies (#213).
- Making old code follow the rules.
- Removing any review.
- Corrections made on an issue before it has a pull request.
- Changing the harness's own rules from another project.

## Journeys

1. The owner reads the design rules, and changes or adds to them for the project.
2. The plan step designs by them and says in the build sheet how they shaped the design. The
   challenge blocks a breach and names the rule.
3. The owner comments "keep this check in the service". The team shows the rule it would add and
   asks. The owner says yes, and merging the pull request makes it a rule of the project.

## Assumptions

- The team can tell a design correction from a change that matters only to this ticket. When it is
  wrong, the owner answers no, or comments again.
- Longer rules make each run cost a little more. Not measured.

## Acceptance criteria

- **AC1** Every project has written design rules for layering, SOLID, no repeated logic, and when a
  class hierarchy, an interface or a design pattern is justified, each said in plain words and
  marked blocking or not. (issue #361, plan line 6)
- **AC2** A class hierarchy, interface or design pattern is used only when the plan names the change
  it makes easier and says what the plain version would look like. (issue #361, plan line 8)
- **AC3** The Python rules and the TypeScript with React rules each hold design guidance in that
  language's own style. Not testable by a scenario: a reader judges the wording. (issue #361, plan
  line 10)
- **AC4** The build sheet of a plan for a change that needs a plan review has "Rules applied": for
  each technology of the project, which of its rules shaped the design and how. A plan without it
  does not count, as in spec 081 AC10. (issue #361, plan line 9; changes spec 081 AC1)
- **AC5** A technology with no rules does not stop any step. The step works by the general rules,
  the owner's page of the plan names each such technology under "Not tried", and a plan that does
  not name it does not count. The health check names it too, so a misspelled name is seen. (owner,
  1 Jan 2027, answer 1; failure case)
- **AC6** A new technology needs only its rule file and its name in the project's settings. The
  spec, plan, challenge, build and review steps then use its rules with no other change. (issue
  #361, all steps, line 2)
- **AC7** The plan challenge blocks on a design only for a breach of a written rule, and names the
  rule. Any other design opinion is recorded and does not block. Failures, security problems and a
  costly choice that was not asked block as before. Not testable by a scenario: telling a breach
  from an opinion is judgement. (owner, 1 Jan 2027, answer 2; issue #361, plan line 11)
- **AC8** Only what a change adds or alters has to follow the design rules. The plan names each old
  breach in the code it touches, and neither the challenge nor the code review blocks on one the
  change leaves as it was. Not testable by a scenario: only a reader knows what already broke a
  rule. (owner, 1 Jan 2027, answer 3; edge case)
- **AC9** When the owner makes a design correction on a pull request, the team asks one numbered
  question that shows the exact text of the rule, whether it is for every technology or one, and
  says when it would suit other projects too. Nothing is added while it is unanswered. Not testable
  by a scenario: recognising a correction is judgement. (owner, 1 Jan 2027, answer 4 and the
  earlier choice of project rules after asking)
- **AC10** When an approver answers yes, the harness adds exactly the text shown to the project's
  own rules in that pull request, once, however often the step runs. It takes the yes from the
  approver's own comment, not from the team's account of it. No other answer adds anything, and a
  team member still cannot change any rule. (owner, 1 Jan 2027, answer 4; keeps spec 002 AC29)
- **AC11** When the harness cannot add the rule, for example because the pull request has a
  conflict, it says why, shows the text for the owner to add by hand, and the step goes on.
  (failure case)
- **AC12** An added rule counts for later work once its pull request is merged. Until then the team
  still follows the owner's comment on that ticket. (edge case)
- **AC13** The rules that work run by hand with Claude reads say what AC2, AC4, AC8 and AC9 ask.
  Not testable by a scenario: it is wording in the project's rules. (issue #361, all steps, line 3)
- **AC14** A plan approved before this release stays approved. A plan revised after it follows this
  spec. (failure case)

## Decisions

- Owner, 1 Jan 2027: a technology with no rules does not stop work, and the plan says so.
- Owner, 1 Jan 2027: the challenge blocks a design only for a breach of a written rule.
- Owner, 1 Jan 2027: old code that breaks a rule is named, not fixed.
- Owner, 1 Jan 2027: a correction becomes a project rule only after asking, and the harness writes
  it into the pull request.
- 14 criteria: kept whole. They share one set of rules, and AC9 to AC12 are one path.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | A reader lists the rules the engineer follows in a new project | Rules for layering, SOLID, repeated logic and patterns, each marked |
| AC2 | Post a plan that adds an interface with one user and no named change | The challenge holds a blocking finding that names this rule |
| AC3 | A reader opens the Python and TypeScript rules | Each has a design section in its language's terms |
| AC4 | Post a plan for a Python project without "Rules applied" | "The plan does not count. Missing: Rules applied. Fix all and comment `/run-next`." |
| AC5 | List `go` as a technology with no Go rules, run the plan step and the health check | The step runs. The owner's page says under "Not tried" that there are no rules for go. The health check says: "No rules for go. Check the spelling, or add .harness/rules/stack/go.md." A plan that leaves go out is refused: "The plan does not count. The owner's page does not say that there are no rules for go. Fix all and comment `/run-next`." |
| AC6 | Add a rule file for `go` and list it | The next plan and review list the Go rules among those they follow |
| AC7 | A reader takes a plan that splits a class in a way no rule speaks of | The challenge notes it and does not block on it |
| AC8 | Change one option in a file that already holds rules in the wrong layer | The plan names the old breach; no blocking finding is about it |
| AC9 | Comment "keep this check in the service" on a plan | A numbered question showing the rule text and "Recommended: yes" |
| AC10 | Answer that question yes, then run the step again | The PR holds the text once in the project's rules. A no, or a team run that tries to write the file, changes nothing |
| AC11 | Answer yes on a PR with a conflict | "The rule was not added: the pull request has a conflict. Add this text to <file> yourself:" followed by the text |
| AC12 | List a team member's rules before and after the merge | The new rule is listed only after it |
| AC13 | A reader opens the rules that hand-run work reads | They hold these four points |
| AC14 | Upgrade a project with an approved plan | The tests step runs with no new approval |
