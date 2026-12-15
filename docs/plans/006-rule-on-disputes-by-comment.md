# Plan 006: Rule on disputed findings by comment, technical design

Technical plan for `specs/006-rule-on-disputes-by-comment.md`. The spec says what and why; this
plan says how. Each check `Cn` names the spec AC it serves; the scenarios in
`tests/features/rule_command.feature` are tagged `@ACn`. No new dependency and no new
architecture decision: the rulings reuse the path `block R3` already takes (spec 002 AC42).

This plan is a change record. The current design lives in `docs/system/`.

## Contract

- **The comment.** Its first words are `/uphold` or `/dismiss`, then one or more finding ids
  (`R3`, `T2`, `Q1`), separated by spaces or commas. Anything after the last id is the reason;
  a leading `:` or `-` is dropped. Ids are case-sensitive, as in `block R3`.
- **The reply.** One comment per ruling comment, posted by whoever runs the harness (the agent App
  in a team run), with one line per id and the marker
  `<!-- harness-command v1 project=<id> comment=<comment id> -->`, the same marker `block R3`
  replies carry. A comment with a trusted reply is never applied again.
- **`harness-ledger ready <pr> [--label]`.** The only way the harness marks a PR ready: refused
  (exit 1, names the open disputes) while any finding is disputed; otherwise marks a draft ready
  for review and, with `--label`, adds `ai:ready-to-merge`.

## Changes

- `vidhi.ledger`: `RULING_COMMAND`, `parse_ruling` (status, ids, reason) and two `Ledger` methods:
  `rule(id, status, by=, reason=)`, which moves a disputed finding to `upheld` or `dismissed` and
  appends `Upheld by the owner (<login>): <reason>.` to its note, and `disputed_ids()`.
- `vidhi.ledgercli.apply_owner_commands`: reads rulings as well as `block R3`, in comment order.
  New helpers: `_latest_rulings` (which comment wins for each id), `_rule_reply`
  (the reply lines), `sync_disputed_label`. `harness-ledger move` keeps the label in step too.
  New subcommand `ready` (`mark_ready`).
- `vidhi.github`: `remove_label` (REST `DELETE .../labels/<name>`; a 404 is not an error) and
  `mark_ready` (GraphQL `markPullRequestReadyForReview`, because REST cannot change a draft);
  `PullRequest.draft`.
- `vidhi.step._gate_refusal`: `fix` is refused while any finding is disputed.
- `vidhi.guard`: no role may mark a PR ready or add `ai:ready-to-merge` except through
  `harness-ledger ready` (`gh pr ready`, GraphQL `markPullRequestReadyForReview`, a gh command
  that adds the label).
- Skills: `triage`, `implement`, `fix` and `run` name the new command and the fix gate.
- Docs: `docs/system/technical-design.md`, `docs/product/review-and-findings.md` (REV-28 to
  REV-37 built), CHANGELOG.

## Checks

- **C1** (AC1, AC2, AC3) An approver's ruling moves a `disputed` finding through `Ledger.move`, so
  the history records `disputed` and the export and metrics see `upheld` or `dismissed` (AC14).
  The reason, when given, is kept in the note; no reason is fine.
- **C2** (AC4) Ids in one comment are handled one by one; a repeated id counts once.
- **C3** (AC5) `vidhi.owner.is_approver_comment` decides, as for the gates and `block R3`. A
  refused comment gets one reply naming the reason (`not an approver` or `posted by Claude`).
- **C4** (AC6) `apply_owner_commands` already runs before the gates in every PR step and in
  `harness-ledger commands`; rulings join it.
- **C5** (AC7, AC8, AC9) Reply lines: `R3: disputed, now upheld.`, the current status for a finding
  that is not disputed with the pointer to a new issue, the open disputed ids for an unknown id.
- **C6** (AC10) Answered comments are skipped by their marker, so an edit after the reply changes
  nothing.
- **C7** (AC11) For each id, only the newest waiting approver ruling applies; each older one gets
  a line naming the comment that replaced it.
- **C8** (AC12) After the rulings are saved, the `ai:disputed` label follows the ledger: added
  while a finding is disputed, removed when none is. A label change that fails is printed and
  retried at the next run; it never undoes a saved ruling.
- **C9** (AC12) Ready in code: `harness-ledger ready` refuses with open disputes; the guard stops
  every role from marking ready any other way (best effort, like every shell check).
- **C10** (AC13) A ledger that cannot be read, or a save GitHub refuses, applies and answers
  nothing; the step stops with a message and the rulings apply next time.
- **C11** (AC15) All waiting rulings are applied in one pass before the gates; `fix` is refused
  while any finding is still disputed, so the upheld findings are fixed together in one round.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
