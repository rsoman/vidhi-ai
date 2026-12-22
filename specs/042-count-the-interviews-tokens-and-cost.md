# 042: Count the issue interview's tokens and cost

- **Status:** built (issue #143)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #143)
- **Technical plan:** `docs/plans/042-count-the-interviews-tokens-and-cost.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #143, asked by the owner on 2026-12-22. Changes spec 034 AC6.

## Goal

The owner sees what the issue interview in their terminal cost, like any other run, so the weekly
metrics show where all the team's tokens go.

## Who it is for

- **The owner**, who runs the interview and reads the weekly metrics.

## Out of scope

- Runs that already report tokens and cost, including the interview on GitHub.
- Records of interviews run before this.
- Claude Code sessions the harness did not start.
- Counting how many turns the interview took.

## Journeys

1. **Interview.** The owner runs `harness-step issue "<rough line>"` and answers the questions.
   Nothing on the screen changes and there is nothing to set up.
2. **Record.** When the issue exists, its run record shows the tokens and estimated cost of the
   interview.
3. **Weekly metrics.** When a PR closes that issue, the PR's row in the weekly file includes the
   interview's tokens and cost.
4. **Not known.** When Claude Code reports nothing, the record and the weekly file say "unknown",
   and the terminal says why in one line.

## Assumptions

- The cost is Claude Code's own estimate, the same kind as for other runs. It can differ from the
  bill. The harness keeps no price list of its own.
- The numbers come from a documented Claude Code feature. The spec does not rely on the files
  Claude Code keeps for resuming a session, whose format Claude Code says can change in any
  release. (Issue #143 named those files.)
- That the numbers arrive from a real interview is checked by hand on the owner's computer,
  Windows too, and reported in the PR. It is not an AC.

## Acceptance criteria

- **AC1** After an interview that creates an issue, its run record holds the input, output, cache
  read and cache write tokens and the estimated cost, under the same names as other run records.
  (issue #143)
- **AC2** The numbers include every model and helper the interview used, and everything after the
  owner clears the conversation or changes the model. (spec 002 AC31; edge cases)
- **AC3** Only this interview is counted. Another Claude Code session open on the same computer at
  the same time adds nothing. (negative case)
- **AC4** When the numbers are missing or cannot be understood, the record shows tokens and cost
  as unknown, never 0 and never a part total the harness knows is incomplete, and the terminal
  says why in one line. (issue #143 question 2; upstream failure)
- **AC5** A failure to count never stops the interview from starting and never changes its result:
  the issue stays created and the exit code is the same. (issue #143; spec 034 AC8)
- **AC6** When the interview ends with an error after an issue was created, the record holds what
  was reported up to then and shows the outcome as an error. (edge case)
- **AC7** When one interview creates several issues, the lowest-numbered issue's record holds the
  tokens and cost. Each other record names that issue and holds none, so nothing is counted
  twice. (repeat case; changes spec 034 AC5 and AC6)
- **AC8** The weekly metrics file adds a closed issue's interview tokens and cost to the row of the
  PR that closes it, in the product owner's share. An interview with unknown numbers counts as a
  run with unknown usage on that row. A record that points to another issue counts as neither.
  (issue #143 requirement; finishes spec 034 AC6 and AC9, which the weekly file does not meet for
  interview records today)
- **AC9** An interview on an issue that no PR closes is not in the weekly file, and the Metrics page
  says so. (edge case)
- **AC10** Only token counts, costs and model names are kept from what Claude Code reports.
  Nothing else in it, such as the account, the email address or the text of questions and answers,
  is stored, posted or written to the terminal. (spec 034 AC10)
- **AC11** Counting sends nothing off the owner's computer and needs no account, service or setting
  from the owner. The owner's own Claude Code settings are not changed. (negative case)

## Decisions

- Spec 002 AC31; spec 034 AC5 to AC10.
- Owner, 2026-12-22: the numbers come from Claude Code's telemetry, received on the owner's
  computer only, not from its session files (changes what issue #143 named).
