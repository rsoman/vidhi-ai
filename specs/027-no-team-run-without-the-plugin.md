# 027: No team run without the harness's plugin, and an unfinished run says why

- **Status:** approved (built, plan 027)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub; the owner chose on 2026-12-21 to fix this before the
  release)
- **Technical plan:** `docs/plans/027-no-team-run-without-the-plugin.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** not needed
- **Source:** issue #113; the architecture review runs of 2026-12-20 on GitHub (issue #106) and
  2026-12-21 on the owner's computer (issue #110).

## Goal

A team step never works without the harness's plugin, which carries the team's rules and the guard
on every tool call. When the plugin is missing, the step stops before the team does anything and
says why. When a run stops without finishing, the owner can see the team's last words, on GitHub
as well as on their own computer, so the cause is never a guess.

## Who it is for

- **The owner**, who must be able to trust that every team run is guarded, and who has to find out
  why a run stopped.

## Out of scope

- Keeping whole transcripts on GitHub in a public repository. That stays as spec 004 AC18 says.
- Why the plugin was missing in a given run. This spec makes the harness notice and say so; the
  setup guide covers how a computer gets the plugin.
- The owner's own Claude Code sessions, which are not team runs.
- Other problems found in the same runs (a traceback for a missing setting, a key file path in
  quotes, a missing `claude` command noticed after the report issue was opened). They get their
  own issues.

## Journeys

1. **Plugin missing.** The owner starts a team step on a computer or runner where the harness's
   plugin does not load. The step stops at once. The team reads nothing and runs nothing. The
   owner sees that the plugin did not load, which step it was and what to do.
2. **Run stops early.** A review on GitHub stops after a few turns without a report. The run's
   log on GitHub shows the team's last message, with anything that looks like a secret masked.
   The owner reads it and knows why.
3. **Normal run.** A run that finishes shows nothing extra.

## Assumptions

- The team's last message is short and is written for the owner. Showing it in a public
  repository's run log is acceptable, even though whole transcripts are not kept there (spec 004
  AC18), on the condition in AC5: it is masked and capped before it is written anywhere (owner,
  2026-12-21).

## Acceptance criteria

- **AC1** Every team step, however it is started (by hand on the owner's computer, by the review,
  the pipeline, the architecture review or the interview on GitHub), checks that the harness's
  plugin is loaded in the run before the team does any work. (issue #113; spec 001 AC29 says no
  team step runs unguarded)
- **AC2** When the plugin is not loaded, the step stops before the team reads or runs anything,
  and its failure says that the harness's plugin did not load, which step it was, and what to do
  next. No findings, issue text or labels are changed by that step. (issue #113; failure message
  rule)
- **AC3** A step stopped under AC2 still leaves its run record, marked as failed with the reason,
  so the metrics count it. (spec 002 AC31)
- **AC4** When a team run ends without finishing its work (it hits its time limit or turn cap,
  ends in an error, or ends without what the step must produce, such as the architecture report),
  the run's output shows the team's last message: on GitHub in the run's log, on the owner's
  computer in the terminal. (issue #113, runs of 2026-12-20 and 2026-12-21)
- **AC5** Before the message under AC4 is written to any log, terminal or file, every value in it
  that looks like a secret is masked and it is cut to at most 2,000 characters, saying when it was
  cut. The message as the team wrote it is never written anywhere by this step. (spec 001 AC28;
  spec 004 AC18; owner, 2026-12-21)
- **AC6** A run that ends with no message from the team says that there was none, instead of
  showing nothing. (edge case)
- **AC7** A run that finishes its work shows no extra message, and runs as today in every other
  way. (non-regression)
- **AC8** A project changes no file for this beyond the usual version update. (spec 001 AC18)

## Decisions

- Spec 001 AC28 (secrets masked in anything the harness posts) and spec 004 AC18 (no whole
  transcripts in a public repository) stay in force. AC5 shows only the last message, masked and
  capped.
- Owner, 2026-12-21: fix this before tagging v0.2.0, then rerun the architecture review on GitHub.
