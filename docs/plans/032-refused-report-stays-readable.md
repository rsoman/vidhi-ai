# Plan 032: A refused report stays readable, and the run record covers the whole run

Technical plan for `specs/032-refused-report-stays-readable.md` (issue #129). Tests are tagged
`spec032_ACn`, mostly in `tests/test_refused_report.py`. No new dependency and no new decision
record.

## Cause

Report issue 128: the helpers read all 208 files and the lead posted a draft. `check_report`
refused it for a long verdict, and the service deleted the draft and wrote only the reason. The
run record said 3 turns and 6 seconds because, with helpers in the background, Claude Code prints
one result message per part and `result_message` kept only the last.

## Changes

- `core/architecture_report.py`: `_verdict` refuses only a missing or empty verdict; new
  `verdict_note` gives the note for a long one (AC5).
- `core/architecture_review.py`: `unfinished_body` takes the refused text and shows it under
  `REFUSED_HEADING` (AC1).
- `services/architecture_review.py`: when the run ended cleanly, left the checkout alone and
  posted a draft that the harness refused, the closed issue shows that draft, defused and cut to
  fit (`_fit`), and the last message is not printed (AC1, AC2, AC4). The marker stays
  `state=unfinished`, so it is never an earlier report and cannot be raised (AC3). A published
  report gets the verdict note.
- `skills/architecture-review/SKILL.md`: the verdict is at most 400 characters (AC6).
- `adapters/claude_cli.py`: `result_message` adds up `num_turns` over every result message.
  `core/run_record.py`: `seconds_between`; `services/run_step.py` sets the record's duration from
  the run's start and end (AC7). Tokens and cost stay as the last result gives them: in run 128
  they covered the whole run (161,003 output tokens against a 6-second last part).
- Changed tests: spec 014's "long verdict is refused" and "no Verdict on an unfinished issue"
  now follow spec 032 (a long verdict is a note; a refused report appears under its own heading).
- Projects change nothing (AC8).
