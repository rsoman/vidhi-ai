# Plan 030: The architecture report names what was read, technical design

Technical plan for `specs/030-architecture-report-names-what-was-read.md` (issue #124). Tests are
tagged `spec030_ACn`. No new dependency and no new decision record.

## Changes

- `core/architecture_report.py`: Coverage takes `Files read: all` or `Files read: path, path`
  instead of `Not read:` (AC1). `_coverage` names each unknown entry once, each file named twice
  once, and a count that does not match (AC3). New `files_not_read(report, expect)`, worked out
  from the harness's file list (AC2). The Mixed message names the part and the value and says to
  write yes or no (AC5).
- `core/architecture_review.py`: `final_body` takes `not_read` and adds the files not read under
  the report (AC2).
- `services/architecture_review.py`: passes `files_not_read`, and a refused report lists its
  problems one per line (AC6).
- `skills/architecture-review/SKILL.md`: the new Coverage line, and Mixed holds only yes or no,
  with an example row (AC4).
- Projects change nothing (AC7).
