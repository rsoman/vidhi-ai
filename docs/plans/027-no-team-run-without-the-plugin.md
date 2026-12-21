# Plan 027: No team run without the plugin, and an unfinished run says why, technical design

Technical plan for `specs/027-no-team-run-without-the-plugin.md` (issue #113). The spec says what
and why; this plan says how. Tests are tagged `spec027_ACn`. No new dependency and no new decision
record. The spec needs no plan review, so this plan is a short change record. The current design
lives in `docs/system/`.

## Cause

A team run loads the vidhi plugin either from a folder (`--plugin-dir`, always on GitHub) or from
the plugins installed on the computer. vidhi-ai has no plugin pin, so a local run on it loaded
none (issue 110 transcript): no skill, no guard, and Claude Code ran anyway. A run on GitHub that
stopped early (issue 106) left no clue, since a public repository keeps no transcript.

## Contract

1. Before Claude starts on any team step, the harness runs the same `claude` command line with the
   prompt `/usage`, in the same environment and with the same plugin folder. `/usage` is answered
   by Claude Code itself (no model turn, no tool; about 2.5 s, checked with Claude Code 2.1.353).
   The first stream-json line, the session init, lists the loaded plugins. `vidhi` missing stops
   the step (AC1, AC2); no init line at all says Claude Code did not start.
2. The stopped step posts a failed run record (`outcome=error`, zero usage, `harness=none`,
   `transcript=none`) whose first line says the plugin did not load (AC3).
3. A run that does not finish (no result line, or an outcome other than ok) shows the team's last
   message: the result text, else the last assistant text (AC4). It is masked with the secret
   patterns and the run's own tokens, then cut to 2,000 characters, before it is put in any output
   line (AC5); none gives a line saying there was none (AC6); a finished run adds nothing (AC7).
4. The architecture review shows the last message for any unfinished run, also when Claude ended
   normally but left no usable report (the issue 106 shape), and once only.

## Changes

- New `core/run_output.py`: reads plugins, whether a session started and the last message from
  stream-json; `shown_last_words` masks then caps.
- New `services/plugin_check.py`: the `/usage` preflight. Its runner, `PREFLIGHT`, is a module
  value so tests replace it; `tests/conftest.py` replaces it for every test with one that loads
  the plugin.
- `services/run_step.py`: the preflight inside `team_env`, the failed record, the last message.
  The two checks after a tests step moved to the new `services/new_tests.py` to keep the file
  under 300 lines.
- `services/interactive_step.py`: the preflight before Claude Code opens in the terminal.
- `core/outcome.py`: `Outcome.last_message`, set by `run_step` whenever the team ran.
- `services/architecture_review.py`: shows `last_message` when the review did not finish.
- No workflow or project template file changes (AC8).
