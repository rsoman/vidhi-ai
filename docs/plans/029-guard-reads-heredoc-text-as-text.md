# Plan 029: The guard reads heredoc text as text, technical design

Technical plan for `specs/029-guard-reads-heredoc-text-as-text.md` (issue #123). Tests are tagged
`spec029_ACn` in `tests/test_guard_heredoc.py`. No new dependency and no new decision record.

## Cause

The guard split a command on newlines before reading quotes, so every line of a heredoc was read
as a command. A report line with an apostrophe could not be parsed, and the guard blocked the
whole command ("Cannot parse the command"). This stopped the architecture review on GitHub
(report issue 122).

## Changes

- New `core/heredoc.py`: `split_heredocs(command)` returns the command lines, with each `<<EOF`
  replaced by a marker word, and the heredoc text; `None` when a heredoc has no end line. It knows
  `<<EOF`, `<<'EOF'`, `<<"EOF"` and `<<-EOF`, and leaves the here-string `<<<` alone.
- `core/guard.py`, `_check_command`: the checks on the whole command (owner commands, `$(`,
  backticks, `HARNESS_ROLE`, secret names in heredoc text) run first, as before (AC2). Then only
  the command lines are split into segments (AC1, AC5). A segment with the marker word counts as
  fed, like a piped one, so a shell or interpreter with no script named is `UNREADABLE_INLINE`
  (AC3). No end line blocks (AC4).
- `_base_list_refusal` reads the same command lines, so heredoc text never matches the base list.
- No role: `decide` returns before any of this, unchanged (AC6).
