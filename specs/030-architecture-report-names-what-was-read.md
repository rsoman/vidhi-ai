# 030: The architecture report names what was read

- **Status:** approved (built, plan 030)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub; the owner added issue #124 on 2026-12-21)
- **Technical plan:** `docs/plans/030-architecture-report-names-what-was-read.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** not needed
- **Source:** issue #124; the architecture review run on GitHub of 2026-12-21 (report issue 122).
  Changes the report format of spec 014 (AC8, AC10).

## Goal

A report is judged on what the review did, not on how well the reviewer copied a long list. Today
the reviewer must name every file it did not read; with 199 of 205 unread it wrote prose instead,
and the report was refused. The reviewer now names the files it read, and the harness works out
the rest from its own list. The parts table's mixed column is just as strict, but the reviewer is
told plainly what to write and the refusal says what to change.

## Who it is for

- **The owner**, who needs a report, or a clear reason why there is none.

## Out of scope

- How many files the review reads. Spec 031 covers that.
- Every other part of the report format, which stays as spec 014 says.

## Journeys

1. **Partial read.** The review reads 120 of 205 files. Its report names the 120. The report on
   the issue says 120 of 205 were read and lists the 85 that were not, as the harness found them.
2. **Full read.** The review reads every file and says so in one line. The report says all files
   were read.
3. **Wrong value.** The reviewer writes "partly" in the mixed column. The refusal names the part
   and the value and says to write yes or no and explain in the purpose.

## Assumptions

- The harness's own list of source files is the truth for what "every file" means, as in spec 014.

## Acceptance criteria

- **AC1** The report's coverage says how many of the project's source files were read and names
  the files read, or says that all were read. It does not have to name the files not read.
  (issue #124)
- **AC2** The published report shows how many files were read and lists the files not read, as the
  harness works them out from its own list of source files and the files the report names. (spec
  014 AC8)
- **AC3** A report whose count does not match the files it names, or that names a file that is not
  one of the project's source files, is refused as incomplete. The refusal names each such file
  once. (spec 014 AC8: never claim more than was read)
- **AC4** The reviewer's instructions say that the mixed column holds only yes or no, with any
  explanation in the purpose column, and show an example row. (issue #124)
- **AC5** A report with another value in the mixed column is refused as incomplete. The refusal
  names the part and the value it found and says to write yes or no. (failure message rule)
- **AC6** When a report is refused, the report issue lists the problems one per line. (failure
  message rule)
- **AC7** A project changes no file for this beyond the usual version update. (spec 001 AC18)

## Decisions

- Owner, 2026-12-21: fix this in v0.2.0, with spec 031, before the release.
