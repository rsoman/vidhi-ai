# 031: The architecture review reads every file, with helpers

- **Status:** approved (built, plan 031)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub; the owner added issue #125 on 2026-12-21)
- **Technical plan:** `docs/plans/031-architecture-review-reads-every-file.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** not needed
- **Source:** issue #125; the architecture review run on GitHub of 2026-12-21 (report issue 122),
  which read 6 of 205 files.

## Goal

The architecture review reads every source file, as spec 014 AC5 promises, however large the
codebase is. One agent cannot read hundreds of files in one run, so the lead engineer splits the
files into groups and hands each group to a helper. Each helper reads every file in its group and
returns notes with evidence. The lead writes the one report from the notes.

## Who it is for

- **The owner**, who wants a review of the whole codebase, not of a sample.

## Out of scope

- The report format, which spec 030 covers.
- Changing which model the step uses. Helpers use the step's model, as every helper in a team step
  does (spec 008).

## Journeys

1. **Large codebase.** The review starts on 205 files. The lead engineer splits them into groups,
   helpers read their groups, and the report says all 205 were read.
2. **A helper fails.** One helper stops before it finishes. Its files are reported as not read,
   and the rest of the report stands.

## Assumptions

- A helper of a team step works under the same role, rules and guard as the step itself, and
  reads only (spec 014 AC3).

## Acceptance criteria

- **AC1** The lead engineer splits the project's source files into groups small enough for one
  helper to read every file in its group, and hands each group to a helper. (issue #125)
- **AC2** Each helper reads every file in its group and returns notes on what it found, with the
  evidence spec 014 AC11 asks for, and the list of files it read. (spec 014 AC5, AC11)
- **AC3** The lead engineer writes the one report from the helpers' notes and its own reading of
  the architecture page, the rules, the decision records and the check results. (spec 014 AC5,
  AC7)
- **AC4** A file counts as read only when a helper or the lead says it read it. The files of a
  helper that did not finish are reported as not read. (spec 014 AC8: never claim more than was
  read)
- **AC5** Helpers change no file, branch or setting, like the review itself. (spec 014 AC3)
- **AC6** The run record's cost and time include the helpers. (spec 014 AC16)
- **AC7** A project changes no file for this beyond the usual version update. (spec 001 AC18)

## Decisions

- Owner, 2026-12-21: split the files across helpers (rather than a stronger model or a minimum
  share read). Fix this in v0.2.0 before the release.
