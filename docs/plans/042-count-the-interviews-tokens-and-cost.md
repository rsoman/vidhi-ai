# Plan 042: Count the issue interview's tokens and cost, technical design

Technical plan for `specs/042-count-the-interviews-tokens-and-cost.md`.

## Contract

**How the numbers arrive.** For the interview only, the harness starts a small web server on
`127.0.0.1` (a free port) and turns on Claude Code's telemetry for that one process, pointed at
it: metrics only, OTLP as JSON (`http/json`), delta temporality, sent every 10 seconds and once
more when Claude Code closes. Logs and traces are off. Each run has a random key in a header, so
another program on the computer cannot add numbers. See
<https://code.claude.com/docs/en/monitoring-usage>.

**What is read.** Two metrics: `claude_code.token.usage` (attributes `type` and `model`) and
`claude_code.cost.usage`. Everything else in a report, identity attributes included, is dropped as
soon as it is read; raw reports are never kept.

**Unknown.** The record says `usage=unknown`, and the terminal one line why, when: the server
could not start; no token numbers or no cost arrived; or any report could not be read (not JSON,
another shape, not delta, a new token type, too large). One bad report makes the whole interview
unknown, because a sum without it would be a part total.

**Run record.** A counted interview record has `in`, `out`, `cache_read`, `cache_write`,
`est_usd` and `models`, and no `turns` (not counted). With several issues, the lowest-numbered
one holds the numbers; each other record holds `usage_on=<that issue>` and none. If posting on
the lowest fails, the next issue holds them.

**Weekly file.** For a merged PR, the terminal interview records on the issue it closes (step
`issue`, no `ran_on`, no `usage_on`) are added to its row: tokens in `tokens_po`, cost, the model
share of cache reads, `ai_runs`, `runs_usage_unknown`, `ran_by` and `harness_versions`. Their time
is left out of `ai_duration_min`, because it is mostly the owner typing. When two merged PRs close
one issue, only the lower-numbered one gets them. No new columns.

## Changes

- `core/interview_usage.py` (new): reads one report and adds reports up.
- `adapters/telemetry.py` (new): the local server and the telemetry settings for Claude Code.
- `services/interactive_step.py`: counts around the Claude Code run (not the plugin check).
- `services/interview_record.py`: writes the numbers, on one issue.
- `core/run_record.py`: `Usage.turns` may be unset; new `Usage.usage_on`.
- `services/metrics_interview.py` (new), `services/metrics.py`: the weekly file.
- No new dependency (standard library only), so no ADR.

## Checks

- C1 (AC1, AC2): a real Claude Code against a fake model server reports all requests, across
  `/clear` and a model change, and on exit. By hand, not in CI.
- C2 (AC11): the telemetry settings go to the interview's process only, in its temporary home, and
  point only at `127.0.0.1`. A company's managed settings can send telemetry elsewhere; the
  interview then reads as unknown.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
