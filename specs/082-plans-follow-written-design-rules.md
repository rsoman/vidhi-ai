# 082: A plan follows written design rules, and a correction becomes a rule

- **Status:** approved (owner, 1 Jan 2027)
- **Owner:** Claude-generated
- **Phase:** v0.4.0 (milestone 3 on GitHub, issue #361, part 2 of 3, second of its two specs)
- **Technical plan:** `docs/plans/082-plans-follow-written-design-rules.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #361 and the owner's answers of 1 Jan 2027 in the project thread. Changes
  spec 001 AC6, spec 046 AC3 and spec 081 AC1, and adds to spec 046 AC1 and AC2.

## Goal

A plan is designed by rules the owner can read, the challenge holds it to them, and a correction
the owner makes once is not needed a second time.

## Words this spec adds

- **Design rules:** the written rules about how code is put together, for every project and for
  each technology.
- **Technology:** a language or framework that a project lists in its settings.
- **Design correction:** a comment in which the owner says how something should have been
  designed, in a way that also applies to later work.
- **Design note:** a design point the team writes for the owner to read. It is not a finding, and
  nothing waits for it.
- **Rule pull request:** a small pull request that holds only an added rule.

## Out of scope

- The builder reporting a gap in the plan instead of guessing, and counting blocking findings
  (part 3 of issue #361).
- Writing rules for further technologies (#213).
- Making old code follow the rules.
- Removing any review.
- Changing or removing an added rule by command: the owner edits the file.
- Changing the harness's own rules from another project.

## Journeys

1. The owner reads the design rules, and changes or adds to them for the project.
2. The plan step designs by them and says in the build sheet how they shaped the design. The
   challenge blocks a breach and names the rule.
3. The owner comments "keep this check in the service". The team suggests a line that adds it as a
   rule. The owner posts that line, and merges the rule pull request it leads to.

## Assumptions

- The team can tell a design correction from a change that matters only to this ticket. When it
  misses one, the owner posts the line unprompted.
- Longer rules make each run cost a little more. Not measured.
- Not tried: a rule pull request on a real repository whose branch asks for checks and approval.

## Acceptance criteria

- **AC1** Every project has written design rules, each in plain words. Blocking: the rules that
  block today, one job for each class and function, and a class hierarchy, interface or design
  pattern only as AC2 allows. Noted only: repeated logic and the rest of SOLID. (issue #361, plan line 6; owner,
  1 Jan 2027)
- **AC2** A class hierarchy, interface or design pattern is used only when the plan names the change
  it makes easier and says what the plain version would look like. The interfaces that the layer
  rules ask for need no such reason. Not testable by a scenario: whether a reason holds is
  judgement. (issue #361, plan line 8)
- **AC3** The Python rules and the TypeScript with React rules each hold design guidance in that
  language's own style. Not testable by a scenario: a reader judges the wording. (issue #361, plan
  line 10)
- **AC4** The build sheet of a plan for a change that needs a plan review has "Rules applied": for
  each technology of the project, which of its rules shaped the design and how, or why none did. A
  plan without it does not count, as in spec 081 AC10. A small change has no such heading and no
  challenge, so its design is checked at code review. (issue #361, plan line 9; changes spec 081
  AC1)
- **AC5** A listed technology with no rules no longer stops a step. The step works by the general
  rules, the owner's page of every plan says "No rules for <name>." under "Not tried", and a plan
  without that sentence does not count. The health check warns and names the technology, so a
  misspelled name is seen. (owner, 1 Jan 2027; failure case; changes spec 001 AC6)
- **AC6** A new technology needs only its rule file and its name in the project's settings. The
  spec, plan, challenge, build and review steps then follow its rules with no other change.
  (issue #361, all steps, line 2)
- **AC7** The plan challenge and the code review block on a design only for a breach of a blocking
  design rule, and name the rule. A breach of a noted rule, and an opinion that no rule covers, are
  design notes. Failures, security problems, a costly choice that was not asked, a broken
  architecture decision, a missed criterion and a promise without a fitting test block as before.
  Not testable by a scenario: telling a breach from an opinion is judgement. (owner, 1 Jan 2027;
  issue #361, plan line 11; changes spec 046 AC3)
- **AC8** Only what a change adds or alters has to follow the design rules. The plan names each old
  breach in the code it touches, and one that the change leaves as it was is a design note. Not
  testable by a scenario: only a reader knows what already broke a rule. (owner, 1 Jan 2027; edge
  case)
- **AC9** When a step reads a design correction from the owner, the team names the technology and
  words the rule, and the harness replies with a ready line, `/add-rule <technology or all> <the
  rule>`, for the owner to post. The suggestion is never itself taken as the command. Not testable
  by a scenario: recognising a correction is judgement. (owner, 1 Jan 2027)
- **AC10** When an approver posts `/add-rule` on an issue or a pull request, at any stage and also
  in a project that has not turned the pipeline on, the harness opens a rule pull request that adds exactly that line to the project's own rules and
  links it in a reply. It only adds: nothing already in a rule is changed or replaced, and a rule
  for all technologies goes with the layer rules. An added rule is blocking. The command is not read
  as an answer to an interview. A team member cannot post it or change any rule. (owner, 1 Jan 2027; keeps spec 002 AC29)
- **AC11** The harness refuses, in one reply that says why, an empty rule, one over 300 characters,
  over more than one line or with hidden characters, a technology the project does not list, and a
  rule that is already there or already waits in a rule pull request. A command from anyone but an
  approver is ignored with the reply other commands give. (failure case; edge cases)
- **AC12** When the harness cannot open the rule pull request, it says why and shows the file and
  the line for the owner to add by hand. (failure case)
- **AC13** An added rule counts once its rule pull request is merged, and the owner only has to
  approve and merge that pull request: no team step runs on it. Posting the command changes nothing
  else: no approval lapses and the ticket's pull request is not touched. (edge case)
- **AC14** The rules that work run by hand with Claude reads hold the design rules of AC1 in short
  form and say what AC2, AC4, AC5, AC7, AC8 and AC9 ask. Not testable by a scenario: it is wording
  in the project's rules. (issue #361, all steps, line 3)
- **AC15** A plan approved before this release stays approved. A plan revised after it follows this
  spec. (failure case)

## Decisions

- Owner, 1 Jan 2027: a technology with no rules does not stop work, and the plan says so.
- Owner, 1 Jan 2027: old code that breaks a rule is named, not fixed.
- Owner, 1 Jan 2027: a correction becomes a rule through a command the owner posts and a separate
  rule pull request. This replaces the earlier answer of a yes that writes into the ticket's pull
  request: that made a spec pull request a code pull request, and the team could have altered the
  text that was approved.
- Owner, 1 Jan 2027: what blocks today stays, plus one job and a pattern with no named change.
  Repeated logic and the rest of SOLID are noted only.
- An added rule is blocking: one that only noted would not hold anything to the correction.
- Design notes are not findings, because every finding has to be closed before an approval counts.
- 15 criteria: kept whole. AC1 to AC8 are one set of rules and AC9 to AC13 one path into it.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Run `harness-rules show engineer` in a new project | Design rules, each marked blocking or noted |
| AC2 | A reader takes a plan that adds a class hierarchy with no named change | The challenge holds a blocking finding that names this rule |
| AC3 | A reader opens the Python and TypeScript rules | Each has a design section in its language's terms |
| AC4 | Post a plan for a Python project without "Rules applied" | "The plan does not count. Missing: Rules applied. Fix all and comment `/run-next`." |
| AC5 | List `go` as a technology with no Go rules, run the health check, then post a plan without the sentence | The health check says "No rules for go. Check the spelling, or add .harness/rules/stack/go.md." The plan is refused: "The plan does not count. The owner's page does not say \"No rules for go.\" Fix all and comment `/run-next`." With the sentence it counts |
| AC6 | Add a rule file for `go`, list it and run `harness-rules show engineer` | The Go rules are in the list |
| AC7 | A reader takes a plan with repeated logic and a split that no rule speaks of | Both appear as design notes, and neither blocks the approval |
| AC8 | A reader takes a change of one option in a file that holds rules in the wrong layer | The plan names the old breach; no finding is about it |
| AC9 | Comment "keep this check in the service" on a plan and let the step run | The reply holds `/add-rule all Keep this check in the service.` or a line close to it |
| AC10 | Post `/add-rule python Keep checks in the service.` on a PR | "Rule added in #12. Merge it to make it count." PR 12 changes only the project's Python rules, by that one line added. The same command from a team member is blocked |
| AC11 | Post `/add-rule golang X` in a project that lists `go` | "The rule was not added: `golang` is not a technology of this project. Use one of: go, all." |
| AC12 | Post the command where the harness may not open pull requests | "The rule was not added: <reason>. Add this line to <file> yourself:" followed by the line |
| AC13 | Post the command on a ticket whose plan is approved, then run `harness-rules show` on the default branch before and after the merge | The approval stands; the line is listed only after the merge |
| AC14 | A reader opens the rules that hand-run work reads | They hold these points |
| AC15 | Upgrade a project with an approved plan | The tests step runs with no new approval |
