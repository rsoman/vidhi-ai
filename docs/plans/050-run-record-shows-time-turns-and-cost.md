# Plan 050: Each run record shows time, turns and estimated cost, technical design

Technical plan for `specs/050-run-record-shows-time-turns-and-cost.md`.

## How this can fail

- **The visible line says more than the record holds.** A terminal interview passes its cost in for
  every issue, also for the issues whose record must not hold it (`usage_on`), and when the usage is
  not known (`counted` is false). A line built from the values alone would show the cost on every
  record, so a reader adding them up would count it several times.
- **A record is no longer read.** A line break in the figures would break `WHOLE_RECORD`. The round
  numbers, the fix round limit and the approvals would then miss the run.
- **A writer is missed.** Team runs, the page status step, the stop for a plugin that did not load
  and the terminal interview all post records.

**Simplest approach that removes each kind.** All four writers already build their record with
`format_record`, and it already takes a `Usage`. The line is built there, from that `Usage`, and one
rule on `Usage` (`holds_numbers`) decides for both the hidden fields and the visible figures whether
turns and cost may be written. No writer changes, so none can be missed or differ. This is the
approach taken.

## Changes

- `core/run_figures.py` (new): one pure function,
  `run_figures(*, duration_s: int, turns: int | None, cost_usd: float | None) -> str`. It returns
  `42 s, 16 turns, estimated cost $0.26`, leaves out what is None or not above zero, and returns
  `""` when nothing is left. A new module because `core/run_record.py` has 267 lines and would pass
  the 300-line limit.
- `core/run_record.py`:
  - `Usage.holds_numbers` (property): true when `usage_on` is 0 and `counted` is true.
    `_usage_fields` uses it for the same two cases it has today, with the same output.
  - `Usage.figures() -> str`: calls `run_figures` with the time, and with turns and cost only when
    `holds_numbers`.
  - `format_record`: after the outcome, adds a space, the figures and a full stop. The GitHub text
    follows as before. With no figures the line is unchanged.
- The cost is formatted from the number, not from the four-decimal hidden field, so a cost such as
  0.00001 still reads `less than $0.01` and is not taken for zero.
- `docs/system/architecture.md`: `run_figures` in the Core row.
  `docs/system/technical-design.md`, "Run records and metrics": the figures in the first line.
- `CHANGELOG.md`, 0.3.0: what changed. Nothing to do on upgrade.
- The product rows (metrics page) and the glossary entry came with the spec. The harness marks the
  rows built.
- No new dependency and no new architecture decision.

What the spec leaves open, and what this plan does:

- A part of a time that is zero stays: `1 min 0 s`, `1 h 0 min 0 s`. The rule that leaves out zero is
  about a whole figure.
- A cost is below one cent when the number itself is under 0.01, checked before it is rounded, so
  0.007 reads `less than $0.01` and not `$0.01`. Other costs are rounded with Python's two-decimal
  format. No thousands separator.
- On a plugin that did not load, the note stays at the end of the first line. That record has no
  figures.

## Promises

1. One function writes the figures, and every run record gets them through `format_record`.
2. Turns and cost are in the first line only when the hidden part of the same record may hold them.
3. The hidden part is the same, character for character, as before.
4. The record stays one visible line and the hidden part, which version 0.2.0's pattern accepts.
5. With no figure to show, the first line is exactly as before.
6. No reader's result changes with the figures in the first line.

## Tests

Scenarios in `tests/features/run_record_figures.feature`, steps in
`tests/bdd/test_run_figures_feature.py`, no network and fixed times.

- AC1: a GitHub record with 42 s, 16 turns and 0.2612 has
  `ok. 42 s, 16 turns, estimated cost $0.26.` followed by the text with the run link.
- AC2: 59, 60, 3599, 3600 and 3725 seconds.
- AC3: 1 turn and 16 turns.
- AC4: a cost of 1.5 reads `estimated cost $1.50`.
- AC5: costs of 0.007, 0.004 and 0.00001 read `estimated cost less than $0.01`; 0.01 reads `$0.01`.
- AC6, Promise 2: no cost; 0 seconds; 0 turns; turns None; usage not known; a record whose numbers
  are on another issue, with a cost passed in.
- AC7, Promise 5: the page status step and a step stopped because the plugin did not load leave the
  first line as before.
- AC8: `run_step` with a result that reached the turn limit shows `5 min 0 s, 60 turns,
  estimated cost $2.00`.
- AC9, Promise 1: `run_step` on GitHub and on the computer, with the same figures, writes the same
  figures text.
- AC10: a terminal interview of 90 s costing 0.30 that creates issues 41 and 42 shows the cost on 41
  only; with unknown usage, both show the time only.
- AC11, Promise 3: the hidden line equals a written-out expected line for a counted run, a run with
  unknown usage and a record whose numbers are on another issue.
- AC12, Promise 6: the same records with and without the figures give equal markers from
  `read_run_records`, equal export lines, equal metrics rows, and the same next round number and fix
  round limit in `run_step`. The export also matches a whole record comment itself, to report one
  that cannot be read, so a damaged record with figures is reported like one without. The other
  checks the spec lists get run records as those markers (from reading the code; there is no test
  for each check).
- AC12, Promise 4: version 0.2.0's pattern, copied into the test, matches a record with figures from
  a GitHub run with no transcript kept.

## Risks

- A later reader that matches the words of the first line would not be caught by a test. The review
  is the check there.
- GitHub reads text between two dollar signs as a formula. The line has one dollar sign, and the run
  link has none.

## Rejected options

- Each writer builds its own figures text: four places to keep the same, and the interview's cost
  rule would be easy to miss.
- Read the figures back from the hidden fields just written: nothing could differ, but the
  four-decimal cost loses very small costs, and parsing our own text is harder to read.
- A test that scans the source files for readers of the `run` kind: a reader using a constant, a
  variable or its own pattern would pass it. The tests with and without figures check the behaviour.
- Put the code in `core/run_record.py` and list the file as too long: the list is meant to shrink.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
