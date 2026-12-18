# 025: The issue interview runs in the owner's terminal

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub, re-scoped by the owner on 2026-12-18 to what the
  first Vaikhari feature needs; the owner kept this spec in v0.2.0 on 2026-12-18)
- **Technical plan:** `docs/plans/025-issue-interview-in-the-owners-terminal.md` (drafted with
  this spec at the owner's request of 2026-12-18; checked again after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #94; the independent audit, Pass 5 C1 (Critical); the 18 Dec progress review,
  which confirmed it and kept it at Critical. Its partner is spec 026, the same interview on
  GitHub: the owner chose on 2026-12-18 that both ways should be possible.

## Goal

The owner can turn a rough line into an issue through the requirement interview of spec 005. Today
that interview cannot happen: the issue step refuses to run outside the harness's step runner, and
the step runner needs a PR or issue number and runs Claude with no way to take the owner's answers.
After this, the owner starts the issue step from their own terminal with the rough line, answers
the product owner's questions there, and gets the issue on yes.

## Who it is for

- **The owner**, who starts each requirement as a rough line and wants it shaped into an issue
  before the spec step.

## Out of scope

- What the interview asks and how (spec 005 and spec 019). This spec only lets it run.
- Running the interview from GitHub, by comments on an issue. That is spec 026.
- The cost of the interview in the weekly metrics. A later spec can add it once an interactive run
  reports its usage.

## Journeys

1. **From a line to an issue.** In the project folder, the owner starts the issue step with a rough
   line. Claude Code opens in the terminal as the product owner. It names possible duplicates, asks
   one question at a time and waits for each answer, shows the decisions and the draft, and creates
   the issue when the owner says yes. The terminal shows the issue's link.
2. **The short form.** The owner asks for the short Q&A instead. The product owner asks a few
   questions at a time, as spec 005 AC8 allows.
3. **Stopping.** The owner leaves before saying yes. No issue is created.
4. **No line.** The owner starts the step with no rough line. It stops before Claude Code starts and
   says how to give one.
5. **Not in a terminal.** The issue step is started where nobody can answer, such as a GitHub
   workflow. It stops at once and says to run it from a terminal, or to use the interview on GitHub
   (spec 026).

## Assumptions

- The interview runs in the owner's own terminal, as a Claude Code session started by the harness
  with the product owner's role.

## Acceptance criteria

- **AC1** The owner starts the issue step from the project folder with a rough line and no number,
  and Claude Code opens in that terminal for the interview. (issue #94, audit Pass 5 C1)
- **AC2** The interview asks its questions in the terminal and waits for the owner's answer to each
  before going on. (spec 005 AC2)
- **AC3** The session runs as the product owner, with that role's rules and the guard's limits,
  exactly as when the harness runs any other team step. (spec 001 AC29, AC30)
- **AC4** When the owner says yes to the draft, the issue is created in the project's repository
  under the project's agent App, and the terminal shows its link. (spec 005 AC7; spec 001 AC13)
- **AC5** When the owner leaves the session before saying yes, no issue is created. (spec 005 AC7)
- **AC6** The owner can ask for the short Q&A when starting the step. (spec 005 AC8)
- **AC7** Started with no rough line, the step stops before Claude Code starts and says how to give
  one. (failure message rule)
- **AC8** Started where no one can answer (no terminal, or a GitHub workflow), the step stops
  before Claude Code starts and says to run it from a terminal or to use the interview label on
  GitHub. (failure message rule; spec 011 AC9; spec 026)
- **AC9** Before Claude Code starts, the step checks the project's settings and the team's GitHub
  access, and stops naming every problem it finds, all at once. (spec 001 AC4; failure message
  rule)
- **AC10** Every other step runs exactly as today, still by number. (non-regression)

## Decisions

- Builds on spec 005 and spec 019; it replaces none of their criteria.
- Both ways are in scope: the owner chose this on 2026-12-18. This spec is the terminal; spec 026
  is GitHub. They are two specs because together they would need 20 criteria, over the limit of 12
  in spec 019 AC6, and each can ship alone.
- The spec stays in v0.2.0: the owner chose this on 2026-12-18.
