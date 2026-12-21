# Plan 031: The architecture review reads every file, with helpers, technical design

Technical plan for `specs/031-architecture-review-reads-every-file.md` (issue #125). Tests are
tagged `spec031_ACn` in `tests/test_architecture_helpers.py`. No new dependency and no new
decision record.

## Changes

- New plugin agent `agents/architecture-reader.md` with tools Read, Grep and Glob only (AC5). It
  reads every file in its group and returns notes with evidence and a `Files read:` line (AC2).
  No `model:` line, so it uses the step's model.
- `skills/architecture-review/SKILL.md`, step 3: the lead splits the files into groups of at most
  15, keeping folders together, and starts one `vidhi:architecture-reader` per group through the
  Agent tool, several at once (AC1). A file counts as read only when a helper lists it or the lead
  read it; the files of a helper that did not finish count as not read (AC4). Step 6: the lead
  writes the report from the notes and its own reading (AC3). The harness's Coverage check
  (spec 030) refuses a report that claims more.
- Run record: helpers run inside the same Claude Code process, so `modelUsage` and
  `total_cost_usd` in the result message already include them, and `Usage.from_result` sums every
  model (AC6). A test pins that.
- Projects change nothing beyond the plugin version (AC7).

## Not yet checked

Needs a real run, so the GitHub rerun is the check: that Claude Code names the plugin agent
`vidhi:architecture-reader`, that helpers inherit the step's model when the agent file names none,
and how long and how much a run of 205 files takes with about 14 helpers.
