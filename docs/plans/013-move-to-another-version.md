# Plan 013: One command moves a project to another harness version

Technical plan for `specs/013-move-to-another-version.md`. The spec says what and why; this plan
says how.

## Contract

`harness-move [X.Y.Z]`, run in the project folder, normally as
`uvx --from git+https://github.com/rsoman/vidhi-ai@vX.Y.Z harness-move`. Without an argument the
target is the version of the command that runs. The argument is how an owner goes back to a version
that has no `harness-move` of its own, and how an unreleased version is refused by name.

Exit codes: 0 moved, declined or nothing to do; 1 moved but the health check did not pass, or a
write failed; 2 refused before writing (usage, not a harness project, unknown version, a place
that cannot be read or changed, GitHub unreachable, inside a team run).

## Changes

- `core/version_places.py` (new): finds the places that name the version (`vidhi_version`, the
  plugin `ref`, each `uses:` line) as spans of the file's text, and rewrites only those spans.
  The `uses:` pattern moves here from the doctor, so both read the same lines; it now also reads a
  quoted value and skips a commented-out line.
- `core/release_notes.py` (new): orders versions, and picks out of a release's notes what a project
  must do: each change marked **Breaking**, the `Upgrade` section and each `Upgrade:` paragraph.
  Notes that hold none of these are shown whole, so nothing is hidden.
- `core/json_text.py`: `value_span`, the position of a nested value.
- `services/move.py` (new): reads the project's files as bytes, reads the released versions and
  their notes from GitHub (`gh api`, ADR 0004), writes all places (restoring the files already
  written if one fails), and runs the health check.
- `cli/move.py` (new): the conversation. `pyproject.toml` gets the `harness-move` script.
- `services/doctor.py`: the drift messages point to `harness-move`.
- No new dependency and no new outside system (GitHub through `gh` already is one).

## Checks

- C1 (AC2): files are read and written as bytes, so CRLF endings and comments survive.
- C2 (AC5): when the target is not the running version, the health check is the target version's
  own, run with `uvx`, because a doctor of one version refuses a project on another.
- C3 (AC7): released means a GitHub release tagged `vX.Y.Z` that is not a draft or pre-release.
- C4 (AC10): every file is read, parsed and checked for write access before the owner is asked.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
