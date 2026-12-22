# Plan 039: the metrics count the questions asked before building, technical design

Technical plan for `specs/039-count-the-questions-before-building.md` (issue #135). Tests are
tagged `spec039_ACn`. No new dependency and no new decision record: the count is one more hidden
line on the issue, read like the other markers.

This plan is a change record. The current design lives in `docs/system/`.

## Contract

- The issue step and the spec step comment `<!-- harness-questions v1 project=<id> step=<step>
  count=<n> -->` on the issue. The lines of one step on one issue add up to one round.
- A step with no line has no known count. The weekly column is then empty, never 0.
- A PR's issue is the first one its description closes (`Closes #n`, `Fixes #n`, `Resolves #n`).

## Changes

- `core/question_counts.py` (new): `issue_named` and `question_counts`. `core/markers.py`: the
  `questions` marker kind. `core/pr_record.py`: `issue_number` and `issue_comments`, with defaults.
- `adapters/metrics_source.py`: reads the comments of the issue a PR closes, one more read.
- `services/metrics_questions.py` (new) and `services/metrics.py`: two new columns.
- `services/export.py`: one `questions` line per PR, issue and step.
- `skills/issue`, `skills/spec`: leave the line. The issue skill puts the interview's count on the
  first issue created only.
- Docs: product rows built, `docs/system/`, changelog.

## Checks

- C1 (AC1, AC2): the weekly row shows each step's count; both skills tell the product owner to
  leave the line.
- C2 (AC3, AC4, AC5): lines add up, 0 shows as 0, and a missing, malformed, other-project or
  untrusted line shows as empty.
- C3 (AC6): the second issue of a split shows empty; the issue skill names the first issue.
- C4 (AC7): the source reads the issue named in the description, and none when there is none.
- C5 (AC8): the export has a line per step with a count, none otherwise.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
