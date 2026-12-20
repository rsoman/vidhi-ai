# Plan 021: Text in any language works on Windows, technical design

Technical plan for `specs/021-text-in-any-language-on-windows.md` (issue #90). The spec says what
and why; this plan says how. Tests are tagged `spec021_ACn`. No new decision record and no new
dependency: the same change issue #75 made in `adapters/git.py`, applied to the other adapters
that start a program.

Drafted together with the spec at the owner's request (2026-12-18), ahead of the AC approval. It is
checked again once the ACs are approved, and changed if they change.

This plan is a change record. The current design lives in `docs/system/`.

## Contract

Every `subprocess.run` in `src/vidhi/adapters/` that uses text mode passes
`encoding="utf-8", errors="replace"`. Text sent on standard input (the gh payload) is encoded as
UTF-8 by the same setting. A timed-out run's partial output, which Python gives as bytes on some
platforms, is decoded the same way by the existing `_text` helper.

## Changes

- `src/vidhi/adapters/claude_cli.py` (line 273): add the encoding; `_text` decodes bytes as UTF-8
  with replacement.
- `src/vidhi/adapters/github_cli.py` (line 64): add the encoding, which also covers the comment
  body sent on standard input.
- `src/vidhi/adapters/launcher.py` (line 169): add the encoding.
- `src/vidhi/adapters/processes.py` (line 24): add the encoding; the output is still thrown away,
  but decoding it can no longer raise.
- A guard test that scans `src/vidhi/` for `subprocess.run(` with `text=True` and no `encoding=`,
  so a new adapter cannot bring the problem back.
- `docs/product/adoption.md`: ADOPT-35 to ADOPT-37 planned (this PR); marked built with the code.

## Checks

- C1 (AC1, AC2, AC3, AC5): each adapter is called with `subprocess.run` patched to record its
  keyword arguments; each call has `encoding="utf-8"` and `errors="replace"`.
- C2 (AC1, AC4, AC6): a real child process (the test's own Python) prints `résumé`, Devanagari, an
  emoji and the byte `0x81`; each adapter's reader returns the text unchanged and the bad byte as
  U+FFFD, on every CI platform.
- C3 (AC2): the gh adapter sends a body with Devanagari and an emoji to a fake `gh` on PATH that
  echoes standard input; the echo matches the body.

Tests go in a new `tests/test_program_text_encoding.py`, beside `tests/test_git_text_encoding.py`,
written first and shown failing on the encoding check.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.

## Changes while building

- C3 does not put a fake `gh` on PATH: the exec form cannot start a `.cmd` stand-in on Windows, so
  the test would have been POSIX only. Instead `subprocess.run` is wrapped so the adapter's own
  call, with its own settings, starts a Python stand-in that echoes the body back as raw UTF-8.
  That runs on every CI platform.
- The gh body is JSON written with `json.dumps`, which escapes every non-ASCII character, so the
  body itself was already safe; the risk was gh's answers and error text, which the fix covers.
- The guard test asks for both `encoding=` and `errors=`, not only `encoding=`, so a strict decode
  that crashes on a bad byte cannot come back either.
- `claude_cli.py` was exactly at the 300-line limit, so its call keeps its arguments on two lines
  (`# fmt: skip`) instead of growing the file or the list of long files.
