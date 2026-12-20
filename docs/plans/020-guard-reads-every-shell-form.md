# Plan 020: The tool guard reads every way a shell or interpreter is started, technical design

Technical plan for `specs/020-guard-reads-every-shell-form.md` (issue #89). The spec says what and
why; this plan says how. Tests are tagged `spec020_ACn`. No new decision record and no new
dependency: it changes the command check in the guard.

Drafted together with the spec at the owner's request (2026-12-18), ahead of the AC approval. It is
checked again once the ACs are approved, and changed if they change.

This plan is a change record. The current design lives in `docs/system/`.

## Contract

The guard's verdict on a shell command stays `Decision(allowed, reason)`. What changes is how a
segment's first program and its inline code are found.

Program name: the last path part, lower case, with a trailing `.exe` dropped, then matched against
a pattern per family:

| Family | Matches | Inline code given by |
|---|---|---|
| POSIX shells | `bash`, `sh`, `zsh`, `dash` | a short-flag cluster that contains `c` (`-c`, `-lc`, `-ec`, `-xc`); long options such as `--login` before it are skipped |
| Python | `python`, `python3`, `python3.N`, `py` | a short-flag cluster ending in `c` (`-c`, `-Ic`, `-Bc`) |
| Node | `node` | `-e`, `-p`, `--eval`, `--print` |
| Perl, Ruby | `perl`, `perl5.N`, `ruby`, `ruby3.N` | `-e`, `-E` |
| PowerShell | `pwsh`, `powershell` | `-c`, `-Command` (any case); `-EncodedCommand`, `-enc`, `-e` are blocked outright |
| Command prompt | `cmd` | `/c`, `/k` (any case) |

The inline code is the rest of the words after the flag, joined, as today.

## Changes

- `src/vidhi/core/guard.py`:
  - `INTERPRETERS` becomes a table of name patterns per family (above), with a helper
    `_interpreter(word) -> str | None` that returns the family.
  - A helper `_inline_code(family, words) -> tuple[str | None, bool]` returns the inline code, and
    whether the form cannot be read (encoded command). It replaces the two `("-c", "-e")` checks in
    `_owner_gate` and `_shell_gate`.
  - `_owner_gate`: uses the helpers; an unreadable form returns a new reason
    `UNREADABLE_INLINE` ("This form of inline code cannot be checked; write the command plainly.").
  - `_shell_gate`: splits the inline code from the helper, not from `words.index("-c")`.
  - `_secret_word` and `_protected_word`: use `_interpreter` instead of the exact-name set, so a
    versioned interpreter's inline code is read as text for secrets and protected paths too.
  - Docstrings say what each helper does and why, in plain words (CLAUDE.md rule 9).
- `docs/product/safety.md`: SAFE-31 to SAFE-34 planned (this PR); marked built with the code.
- `docs/system/technical-design.md`: the guard paragraph lists the families (with the code).

## Checks

- C1 (AC1, AC7): `bash -lc 'gh auth token'`, `sh -ec 'gh pr merge 1'` and `zsh -xc 'gh auth token'`
  are blocked with the same reason as `bash -c` of the same script; the token never appears in the
  reason.
- C2 (AC3, AC4): `python3.12 -c "open('.harness/x','w')"`, `/usr/bin/python3 -c ...` and
  `python.exe -c ...` are blocked as a protected-path write.
- C3 (AC5): `pwsh -Command "gh auth token"` and `cmd /c gh pr merge 1` are blocked.
- C4 (AC6): `pwsh -EncodedCommand <base64>` is blocked with the unreadable-form reason.
- C5 (AC8, AC9): `python3.12 -m pytest`, `bash scripts/build.sh`, `bash -lc 'echo ok'` and
  `pwsh -Command "Get-Date"` are allowed.
- C6 (AC10): C1 to C4 hold for every role in the project's roles table.

Tests go in `tests/test_guard_commands.py`, next to the existing command checks, written first and
shown failing.

## Risks

- A legitimate command that uses an unusual flag cluster may now be blocked. The reason says what
  to write instead, and AC8 and AC9 pin the common forms.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.

## Changes while building

- The family table and the two helpers live in a new core module, `vidhi.core.shell_forms`, not
  in `guard.py`, which was already well over the file size limit. The guard imports it; the layers
  do not change.
- Two more forms count as unreadable under AC6, because they are the plainest way around AC1 once
  `-lc` is closed: a shell or interpreter fed by a pipe with no inline code and no script named
  (`echo 'gh auth token' | bash`), and any shell or interpreter started by `xargs`
  (`xargs -I{} sh -c '{}'`). PowerShell's `-Command -` and `-File -` (code from the pipe) are
  unreadable too.
- A shell or interpreter is found anywhere in the words, so a launcher in front (`uv run`,
  `timeout`) does not hide it, except after a command that only reads or prints (`cat`, `grep`,
  `ls`, `echo`), whose arguments never run.
