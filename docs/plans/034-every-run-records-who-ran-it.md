# Plan 034: Every run records who ran it and what it cost, technical design

Technical plan for `specs/034-every-run-records-who-ran-it.md` (issue #133). Tests are tagged
`spec034_ACn` in `tests/test_run_ran_by.py`. No new dependency and no new decision record.

## Changes

- `core/run_record.py`: the marker gets `ran_by=<login>` (percent-encoded, `unknown` when empty), AC1,
  AC10. `Usage` gets `counted`; when it is False the marker has `duration_s` and `usage=unknown` and
  no token or cost fields (AC6).
- `services/run_by.py` (new): the login from the owner's sign-in (AC2) or from the workflow's
  environment (AC3). A bot, a schedule or no actor says `automatic`.
- `RunPlace.ran_by` (`services/run_step.py`) carries it to both places a record is written.
  `harness-step` sets it from the sign-in; `place_from_env` sets it on GitHub.
- `services/interview_record.py` (new) and `interactive_step`: after Claude Code ends, record on
  each issue a `[bot]` opened since the start (AC5 to AC8).
- `adapters/github_issues.py`: `issues_opened_since`.
- `services/metrics.py`: columns `ran_by` and `runs_usage_unknown` (AC4, AC9). Token and cost
  sums already skip records without those fields.

## Choices to know

- AC2 says the owner's login "from the project settings". The settings can name several approvers,
  so the record uses the login of the owner's own GitHub sign-in, the one thing a team run cannot
  fake (as the architecture review already does). When it cannot be read the record says `unknown`.
- A run that no longer finds the plugin posts its failed record with the same `ran_by`.
- An interview with several issues puts the same record on each.
- Not covered: counting an interview's tokens from Claude Code's own session files.
