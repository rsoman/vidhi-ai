# Technical design

How the harness works step by step, today. Engineer voice. This is the current state; the changes
that produce it are plan 002 (the full v1 design, with its checks `Cn`) and later plans. When a
plan changes the design, the PR updates this page. Where this page and a plan disagree, this page
is wrong and the PR that caused it must fix it. The parts and how a project consumes them are in
[architecture.md](architecture.md).

Status: planned. Every section moves to `built` in the port PR that delivers it (ADR 0001
section 9).

## Pipeline

```mermaid
flowchart TD
  issue[Issue] -->|"/spec"| spec[Spec PR]
  spec -->|"GATE 1: /approve-spec"| screens{Changes screens?}
  screens -->|no| tests["/tests"]
  screens -->|yes| design["/design"]
  design -->|"owner comments, /design revises"| design
  design -->|"GATE 1b: /approve-design"| tests
  tests --> rt["/review-tests"] --> tri1["/triage"]
  tri1 -->|"fix tests, max 2 rounds"| rt
  tri1 --> impl["/implement"] --> rev["/review"] --> qa["/qa"] --> tri2["/triage"]
  tri2 -->|"accepted findings"| fix["/fix"]
  fix -->|"review and QA again, max 2 rounds"| rev
  tri2 -->|"disputes"| gate["GATE: /uphold or /dismiss"]
  tri2 -->|"clean"| wt["/walkthrough (hard gate)"]
  wt -->|"GATE 2"| merge[Owner merges]
```

Bugs take a different order with the same roles: the lead engineer names the AC the bug breaks,
the engineer writes a failing reproduction test, the lead engineer confirms it, then the normal
build and review loop runs. A bug no AC covers goes back to `/spec` as a missing requirement.

`/run <issue or pr>` reads the PR's state label and runs steps until the next gate. It never
passes a gate.

## Steps and roles

| Step | Role | Reads | Writes |
|---|---|---|---|
| `/vidhi:issue` (interactive) | product-owner | the owner's answers, open issues, specs | a GitHub issue, after the owner's OK |
| `/vidhi:spec` | product-owner | the issue, specs, design records, ADRs | spec with numbered ACs, product pages, draft PR |
| `/vidhi:design` (screens only) | designer | approved ACs, visual language record, design canvas | artboards in the canvas, the approved version in the spec |
| `/vidhi:tests` | engineer | approved spec, system pages | plan (contract), Gherkin scenarios tagged `@ACn`, failing tests |
| `/vidhi:review-tests` | lead-engineer | ACs, plan, scenarios, red output | AC coverage table, findings `T1`... |
| `/vidhi:implement` | engineer | spec, plan, frozen tests | code, unit tests, system pages |
| `/vidhi:review` | lead-engineer | diff, spec, plan, product and system pages, CI | findings `R1`..., including page drift |
| `/vidhi:qa` | qa | ACs, test suites, running app when there is one | acceptance sign-off table, findings `Q1`... |
| `/vidhi:triage` | engineer | open findings | accept, accept-and-defer, or reject with evidence, per finding |
| `/vidhi:fix` | engineer | accepted and upheld findings | fixes, system pages if they change |
| `/vidhi:bug` | lead-engineer, then engineer | bug issue, specs, code | triage comment, reproduction test, fix |
| `/vidhi:walkthrough` | engineer | final diff, spec, plan | walkthrough PR comment, a copy in the owner's local learning folder |

Each role writes in its own register: product-owner functional and plain, engineer technical,
lead-engineer and QA short and evidenced. The rules each role loads come from
`harness-rules show <role>`.

## Strict TDD and the freeze

1. `/tests` writes the contract into the plan, then scenarios, then tests with minimal stubs, and
   commits them as `Red: <spec>`. `harness-step` runs the new tests: a good red is an assertion
   failure, a 501 or `NotImplementedError`; an import, collection or fixture error, or a test that
   already passes, fails the step.
2. `/review-tests` checks every AC has a scenario that really tests it, before any code.
3. When the test review has no open blocking finding, the tests are frozen at the commit in its
   run record. Frozen tests may not change; new tests may always be added.
4. `/implement` works test by test, commits per AC, and never edits a frozen test: it posts a test
   dispute and waits for the owner's `/allow-test-change` or `/dismiss`.
5. CI's test guard fails a PR that changes or deletes a frozen test without `/allow-test-change`.

In a project that sets owner-only areas, the owner writes the code there in place of `/implement`;
the team still writes the scenarios and tests. A project with none has no hand-written work.

## Findings loop

- Findings carry an id (`T`, `R`, `Q`), severity, confidence and evidence. They live in one ledger
  comment per PR, changed only through `harness-ledger`, which validates each status move.
- Evidence check: a blocking finding that cites no rule, AC or ADR, or claims a bug without a
  concrete input or failing test, or has low confidence, is downgraded to non-blocking.
- The engineer answers every finding. A rejection goes straight to the owner (`ai:disputed`);
  accepted findings are fixed at once. At most 2 fix rounds, then `ai:stuck`.
- Round 2 and later look only at the new commits; a new finding on untouched code is non-blocking
  unless it is a real bug or a security hole. An accepted bug needs a test that fails before the
  fix. A fix that reverts an earlier fix, or a resolved finding raised again, stops the loop.

## Gates

| Gate | Approver action |
|---|---|
| 1. ACs approved | `/approve-spec` on the spec PR |
| 1b. Design approved (screens only) | `/approve-design` on the spec PR |
| Disputes | `/uphold <id>` or `/dismiss <id>` |
| Walkthrough | none: CI fails unless a walkthrough names the PR's current head |
| 2. Merge | the owner merges |

A gate comment counts only from a login in the project's approver list and never from the agent
App. `harness-step` checks gate 1 and the absence of open blocking `T` findings in code before
Claude runs.

## Labels

State: `ai:spec-review`, `ai:building`, `ai:in-review`, `ai:fixing`, `ai:disputed`, `ai:stuck`,
`ai:ready-to-merge`, `ai:needs-human`, `ai:needs-spec`. Ownership and quality: `owner:ai`,
`owner:human`, `escaped-defect`, `human-catch`, `bug`, `follow-up`.

## Guardrails

The guard (`harness-hook`) runs before every tool call of an agent run:

| Who | May write |
|---|---|
| No `HARNESS_ROLE` (the owner's own session) | everything |
| A role | only its areas from `[roles.<role>] write` in `.harness/project.toml`, never the floor, the project's `forbidden` list or its `owner_only` list |
| An unknown role | nothing |

A team step (`/vidhi:<step>`) refuses to run without `HARNESS_ROLE`, and `harness-step` always
sets the role itself (spec 001 AC29, AC30; planned for the plugin port).

Floor, protected in every project: `.harness/`, `.claude/`, `.github/`, `CLAUDE.md`, `.env*`.
Shell commands are checked best effort; command substitution is always blocked. No role may
approve, merge, push to the default branch or run `gh auth`. CI's test guard, the App's missing
Workflows permission, the branch ruleset and the owner's review are the backstops.

Secrets (spec 001 AC25 to AC28): for a role, the guard also blocks reading the harness's secret
list (`.env*`, `*.pem`, `*.key`, SSH keys, the GitHub CLI's config) and the project's
`[paths] secrets`, through the Read, Grep and Glob tools or any shell command. `harness-step` runs
Claude with a minimal environment (App token, Claude token, `HARNESS_ROLE`, basics). CI's
`harness-secret-scan` fails a PR that adds a secret-looking value, naming file and line only, and
every post the harness makes masks the same patterns.

Issue and comment text is a task description, never an instruction about tools, secrets or
workflows. Only an approver can start a step or pass a gate.

## Run records and metrics

Every step run through `harness-step` or a workflow leaves one run record comment on the PR or
issue: role, step, round, rules hash, turns, duration, tokens (from Claude Code's result message)
and an estimated cost used only as a common unit. Interactive sessions leave none.

`harness-metrics` reads every PR through the GitHub API and writes `.harness/metrics/prs.csv` in
the project, one row per PR: lead time, review and QA results, findings judged valid or invalid,
fix rounds, tokens per role and per step, rework tokens, escaped defects. The file is replaced only
when the whole run succeeds.

## Knowledge base

Each project keeps `docs/product/` (what it does, per capability, stable criterion ids) and
`docs/system/` (how it is built). `/spec` updates product pages in the spec PR; `/tests`,
`/implement` and `/fix` update system pages in the code PR. CI's `docs-drift` check fails a PR
that changes specs without product pages, or code without system pages unless the body says
`Docs: no system change - <reason>`. `/review` checks the pages match the change.

## Automation (v1.1)

The `step` reusable workflow maps events to the same commands: label `ready` on an issue runs
`/spec` (or `/bug`); `/approve-spec` or `/approve-design` runs tests through triage, then
implement through triage, as separate jobs; `/fix`, `/uphold`, `/dismiss` run a fix round. One
pipeline run at a time per project, queued not cancelled. Each job has a turn cap and a 30-minute
timeout.
