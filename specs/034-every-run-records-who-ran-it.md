# 034: Every run records who ran it and what it cost

- **Status:** approved (built, plan 034)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #133)
- **Technical plan:** `docs/plans/034-every-run-records-who-ran-it.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** not needed
- **Source:** issue #133, split from #85 on the owner's word, 2026-12-21. Finishes spec 002 AC31.

## Goal

Every run that spends tokens leaves a record that says who ran it, which step it was, what it
cost and how it ended, so the owner can see where tokens go from the first Vaikhari trial run.
Today a team run records the cost but not the person, and the issue interview in the owner's
terminal leaves no record at all.

## Who it is for

- **The owner**, who reads the weekly metrics to see where the tokens go and who started each run.

## Out of scope

- The step a finding first came from (its own issue, #134) and question rounds per spec (#135).
- Evals (backlog, #136).
- Tokens spent by Claude Code sessions the harness did not start.

## Journeys

1. **Team run on the owner's computer.** The owner runs the review step on a PR. The run record
   says the owner ran it, with the cost as before.
2. **Team run on GitHub.** A team member puts the `interview` label on an issue. The run record
   names that member, not the agent App that posts the record.
3. **Terminal interview.** The owner runs `harness-step issue "<rough line>"` and answers
   questions. When the issue exists, a run record on it says the owner ran the interview, how long
   it took, and that the cost is not known.
4. **Weekly metrics.** The weekly file shows, per PR and step, who ran it, and shows a cost that
   was not known as "unknown", never as 0.

## Assumptions

- "Who ran" is the GitHub login of the person who started the run: on the owner's computer the
  owner's login from the project settings, on GitHub the person who started the workflow, put on
  the label or wrote the command. A scheduled or automatic run says `automatic`.
- A terminal interview cannot report tokens or cost (Claude Code gives none for an interactive
  session), so its record says they are unknown. Counting them from the session's own files is
  not part of this spec.
- Records written before this spec have no "who ran". They stay readable and show "unknown".
- MET-1, MET-5 and MET-6 are already marked built on the Metrics page; this spec adds the one
  missing part of MET-1 and changes no other status.
- That the weekly file's token and cost columns are filled on a real run is checked by hand on the
  first runs after the release, and reported in the PR; it is not an AC.

## Acceptance criteria

- **AC1** Every team run record names who ran the step, in addition to everything it names today.
  *(issue #133 point 1; spec 002 AC31)*
- **AC2** For a run on the owner's computer, who ran is the owner's login from the project
  settings. *(issue #133 point 1)*
- **AC3** For a run on GitHub, who ran is the person who started the workflow, put the label on or
  wrote the command; it is never the agent App that posts the record. A run no person started
  says `automatic`. *(issue #133 point 1)*
- **AC4** A run record written before this spec, with no "who ran", still reads. The metrics show
  its "who ran" as "unknown" and do not fail. *(upgrade edge case)*
- **AC5** The issue interview in the owner's terminal leaves a run record on the issue it creates,
  naming the owner, the step, the harness and plugin versions, the model, the start and end times
  and the outcome. *(issue #133 point 2)*
- **AC6** That record shows tokens and cost as unknown, not 0, and the weekly metrics file does
  the same for them. *(issue #133 point 2; avoids a false 0)*
- **AC7** An interview that ends with no issue created (the owner quits, or Claude Code fails)
  posts no record, because there is nowhere to post it, and the terminal says so in one line.
  *(negative case)*
- **AC8** A failure to post the record never changes the interview's result: the issue stays
  created, and the terminal says the record was not posted and why. *(upstream failure)*
- **AC9** The weekly metrics file shows, per PR and step, who ran it, next to the existing token
  columns. A run with several people shows each. *(issue #133 point 1; spec 002 AC32)*
- **AC10** The run record, its marker and the weekly file never hold more about the person than
  their GitHub login. *(privacy)*

## Decisions

- Spec 002 AC31, AC43; spec 026 (the interview on GitHub, whose run already has a record).
- Owner decision 2026-12-21: #85 is split; this is part 1.
