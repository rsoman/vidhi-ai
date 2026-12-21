# 028: Team runs may use the tools their rules allow

- **Status:** approved (built, plan 028)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub; the owner chose on 2026-12-21 to fix this before the
  release)
- **Technical plan:** `docs/plans/028-team-runs-may-use-their-tools.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** not needed
- **Source:** issue #119; the architecture review run on GitHub of 2026-12-21 (report issue 118).

## Goal

A team run can use every tool its role's rules allow, without anyone there to approve each call.
Today Claude Code refuses every command and every read outside the project folder in a team run,
because nothing approves them, so no team step can do its work. The harness's guard, which already
decides what each role may do, becomes the one that approves. A short base list of things no team
run may ever do is also enforced by Claude Code itself, as a second line that does not depend on
the guard.

## Who it is for

- **The owner**, whose team steps must be able to run on GitHub and on their own computer, and who
  must be able to trust that a team run never does what the rules forbid.

## Out of scope

- The owner's own Claude Code sessions, which are not team runs. They keep asking as today.
- Changing what each role may do. The guard's rules stay as they are.
- A per-project base list. The base list is the same in every project.

## Journeys

1. **Normal team run.** The architecture review starts on GitHub. The lead engineer loads its
   rules, reads the report issue, the file list and the code, and posts its report. Nobody is asked
   to approve anything.
2. **Forbidden call.** In a team run, the team tries something its role may not do, or something
   on the base list. The call is refused with a reason, and the run goes on or stops as it would
   for any refused call.
3. **Owner's own session.** The owner opens Claude Code in the project. Claude Code asks before
   commands as it always has.

## Assumptions

- Claude Code applies deny rules whatever the guard answers. Anthropic's documentation says so
  ("Precedence among rules, hooks, and mods" on the permissions page, checked 2026-12-21).

## Acceptance criteria

- **AC1** In a team run, every tool call the guard allows for the run's role goes ahead without
  anyone approving it, on GitHub and on the owner's computer, including reading the harness's own
  plugin folder and running the harness's commands. (issue #119)
- **AC2** In a team run, every tool call the guard blocks stays blocked, with the guard's reason,
  as today. (non-regression; spec 001 AC29)
- **AC3** When the guard cannot answer for a call (it fails, crashes or takes too long), the call
  is not approved. (failure case; spec 001 AC29)
- **AC4** Every team run also carries a base list that Claude Code itself refuses, whatever the
  guard answers. The list is: downloading or sending data with network tools other than the
  GitHub command (`curl`, `wget`, `nc`, `ssh`, `scp`); running a command as another user (`sudo`,
  `su`); and changing the harness's protected files (`.harness/`, `.github/`, `.claude/`,
  `CLAUDE.md`, `.env` files). (owner, 2026-12-21)
- **AC5** A call refused under AC4 says that the base list refused it. (failure message rule)
- **AC6** Outside a team run, the guard approves nothing and the base list does not apply: the
  owner's own sessions behave exactly as today. (out of scope guard)
- **AC7** A project changes no file for this beyond the usual version update. (spec 001 AC18)

## Decisions

- Owner, 2026-12-21: both layers, the guard approving what it allows plus a short base list that
  Claude Code enforces itself. Fix before tagging v0.2.0, then rerun the architecture review on
  GitHub.
