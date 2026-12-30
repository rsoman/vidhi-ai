# 074: Every team message says what was found and what to do

- **Status:** approved (owner); built (issue #292)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #292)
- **Technical plan:** `docs/plans/074-every-team-message-says-what-was-found-and-what-to-do.md`
  (written by the engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #292 and the owner's points of 2026-12-29 (retrospective of #214). Amends spec
  053 AC1 and AC9, spec 057 AC5 and AC7, and spec 067 AC7 in how they word the messages.

## Goal

The owner decides from a team message alone: it says first whether the owner has to act, then what
was found in plain words, and the status comment shows how far the ticket is.

## Words this spec adds

- **Team message:** a comment the harness or the team posts to the owner on an issue or PR: the
  next-step message, the reply to a command, the note that a feature is queued, and the status
  comment. Run records, review reports, the findings list, the explanation report and the
  interview's questions are not team messages.
- **State line:** the first line of a team message, one of the three states in AC1.
- **Phase list:** the lines of the status comment that show the spec, the plan, the tests and the
  code, each with where it stands.

## Out of scope

- The wording of the interview's questions, and batching them (#293).
- The commands missing at the plan gate (#287) and options with their impacts for an accepted risk
  (#291).
- Checking again only the part a small fix changed (#296).
- The spec of the findings' plain words themselves: this spec only uses them (spec 061).

## Journeys

1. The owner opens a PR on a phone after a stop. The first line says `Your turn.`, then comes the
   comment to post. Below it each problem to decide is explained with an example and says what
   `/uphold` and `/dismiss` do.
2. The owner opens the PR while QA runs. The status comment says `The team is working. Do nothing.`
   and shows the spec and plan as approved, the tests as done and the code as working.
3. The owner merges the PR. A minute later the status comment says `Done.` and nothing asks the
   owner to act.

## Assumptions

- The three states are the only first lines. A message that asks for an action is `Your turn.`,
  also a refusal of a command, because the owner has to write another one.
- A finding that stops for the owner has plain words (spec 061). Where it has none, AC6 applies.
- GitHub shows merged PRs and the harness can read that a PR is merged; how the harness learns of a
  merge is for the plan, with the limit in AC9.
- A comment holds at most 65,536 characters, GitHub's own limit.
- The risk list of spec 071 is a team message, so it starts with `Your turn.`

## Acceptance criteria

- **AC1** Every team message starts with one of three lines: `Your turn.` when the owner has to
  write a comment or press a button, `The team is working. Do nothing.` when the team goes on by
  itself, or `Done.` when the ticket is finished. (issue #292 line 1; amends spec 053 AC1)
- **AC2** A team message that starts with `Your turn.` names every comment to write or button to
  press, and one that starts with another line names none. (issue #292 line 1; spec 053 AC2)
- **AC3** Each problem the owner has to decide is explained in this order: its id and a title, what
  happens with one example, why it matters, what the team proposes, then one line for each command
  that says what that command does, for example "Comment `/uphold R3` and the team fixes it." and
  "Comment `/dismiss R3` and it stays as it is." (issue #292 line 2; spec 061)
- **AC4** The reviewers' instructions say that a finding which can stop for the owner is written
  with a title, what happens with one example, why it matters and what should happen. (issue #292
  line 2; AC3 depends on it)
- **AC5** A text about a problem is never cut inside a sentence and never ends in "...": a long one
  stops after its last whole sentence within 400 characters, and says where the whole text is. (issue
  #292 line 2; failure case)
- **AC6** A problem with no plain words is shown as its id and its text from the review in whole
  sentences as AC5 says, with the line "The team wrote no plain explanation." under it, and still
  has its command lines as AC3 says. (issue #292 line 2; failure case)
- **AC7** A stop never pastes the team's whole last answer as its reason. A stop the team asked for
  shows the team's numbered questions, and a stop with no question and no reason says "The team
  stopped and gave no reason." with a link to the run. (issue #292 What happens today; failure case)
- **AC8** When the explanations of the problems to decide pass 60,000 characters in all, the message
  explains as many whole problems as fit and names each other one by its id and title, with the line
  "The others are in the findings list." and the link to it. (GitHub limit; failure case)
- **AC9** The status comment shows a phase list: the spec, the plan, the tests and the code. The
  spec and the plan each show `not started`, `working`, `needs your approval` or `approved`, and the
  tests and the code show `not started`, `working` or `done`. A plan that the spec says needs no
  approval shows `not needed`, and a phase the ticket does not have is left out. (issue #292 line 3)
- **AC10** Within 2 minutes after the merge of a PR, the status comment on its issue and on the PR
  starts with `Done.`, shows every phase as `approved`, `not needed` or `done`, and asks for no
  action; the totals line stays (spec 067 AC7). (issue #292 line 3; amends spec 057 AC5)
- **AC11** When a run ends without finishing or the pipeline is switched off, the status comment
  starts with `Your turn.` and says what to do, and never says that a step runs. (spec 057 AC7)
- **AC12** When the records for a phase cannot be read, the status comment still shows its state line
  and the phases it knows, and shows "Not known: <phase>, because <reason>." for the others. It
  guesses none. (failure case)

## Decisions

- Three states only, as the owner asked, so a queued feature uses `The team is working. Do nothing.`
  with a second line that says it waits behind the other.
- The plain words already exist on each finding (spec 061) and are used today only when a finding is
  put off. This spec uses them for every message to the owner.
- The spec has 12 criteria and one capability page, Build, so it stays whole.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Cause a plan stop, a running step, a queued feature, a refused `/approve-plan` and a merge | The first line is `Your turn.`, `The team is working. Do nothing.`, `The team is working. Do nothing.`, `Your turn.` and `Done.`; no team message starts with anything else |
| AC2 | Read the five messages of AC1 | `Your turn.` messages hold a line such as "Comment `/run-next` to carry on."; the others hold no "Comment" and no button |
| AC3 | Stop with a finding R3 that has plain words, and one the owner alone decides | R3, its title, "What happens: <text and example>", "Why it matters: <text>", "The team proposes: <text>", "Comment `/uphold R3` and the team fixes it.", "Comment `/dismiss R3` and it stays as it is." |
| AC4 | Read the instructions of the review, QA, plan challenge and spec review | Each says to write the title, what happens with an example, why it matters and what should happen for a finding that can stop for the owner |
| AC5 | Stop with a finding whose text has 900 characters in four sentences | The text stops after the last whole sentence within 400 characters, with "The whole text is in the findings list." and no "..." |
| AC6 | Stop with a finding that has no plain words | Its id and text in whole sentences, "The team wrote no plain explanation.", and both command lines |
| AC7 | Stop at the round limit with a long last answer from the team; then a stop with none | The answer is not pasted, the numbered questions are shown; the second shows "The team stopped and gave no reason." and the run link |
| AC8 | Stop with 40 findings of 2,000 characters each to decide | Whole problems up to 60,000 characters, then "R31: <title>" for each other and "The others are in the findings list." with the link |
| AC9 | Look at the status comment at the spec gate, the plan gate, while the tests are written and during QA; then a ticket with no plan review | "Spec: needs your approval", "Plan: needs your approval", "Tests: working", "Code: working"; "Plan: not needed" |
| AC10 | Merge a PR that closes an issue | Within 2 minutes both comments start `Done.`, every phase is `approved`, `not needed` or `done`, the totals line is there |
| AC11 | Cancel a run; switch the pipeline off during one | `Your turn.` with "Comment `/run-next` to start it again." and no "Now:" line |
| AC12 | Make the run records of the tests phase unreadable | The state line, "Not known: Tests, because <reason>." and the other phases as they are |
