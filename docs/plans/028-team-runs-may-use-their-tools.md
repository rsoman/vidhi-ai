# Plan 028: Team runs may use the tools their rules allow, technical design

Technical plan for `specs/028-team-runs-may-use-their-tools.md` (issue #119). Tests are tagged
`spec028_ACn`. No new dependency and no new decision record. A short change record; the current
design lives in `docs/system/`.

## Cause

Claude Code refuses a shell command, or a read outside the working folder, that no allow rule
covers when nobody can approve it (`-p`). The guard hook exited 0 for an allowed call, which is no
decision: "staying silent doesn't approve it" (Claude Code hooks docs). Team runs start in an
empty home folder with no settings, so every command was refused.

## Changes

- `cli/hook.py`: in a team run, an allowed PreToolUse call also prints
  `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow"}}`
  (AC1). Blocked calls exit 2 as before (AC2, AC3). No role prints nothing (AC6).
- New `core/base_list.py` and `core/team_settings.json`: the base list, as reasons for the guard
  and as deny rules (`Bash(curl *)`, `Edit(.github/**)` and so on) for Claude Code. A test checks
  that the file matches the list.
- `core/guard.py`: `decide` refuses the base list on top of the role's rules and names it (AC5);
  when both refuse, both reasons are given, so earlier reasons stay.
- `adapters/claude_cli.py`, `adapters/claude_interactive.py`: every team command line passes
  `--settings <team_settings.json>` (AC4). A file, not inline JSON, because Windows can mangle
  quotes in arguments. Claude Code applies deny rules whatever a hook returns (permissions docs,
  "Precedence among rules, hooks, and mods").

## Checked

In the sandbox with Claude Code 2.1.353: `claude -p /usage --settings team_settings.json
--plugin-dir <checkout>` starts, loads vidhi and prints no settings warning. A real tool call needs
a model run, so the GitHub rerun of the architecture review is the end-to-end check.
