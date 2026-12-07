# 002: Harness v1 (AI delivery team)

- **Status:** approved (owner, 2026-12-06)
- **Owner:** Claude-generated
- **Phase:** 0 (milestone M0). v1 by 13 Dec 2026, v1.1 by 20 Dec 2026
- **Technical plan:** `docs/plans/002-harness-v1.md`. **Decision record:** ADR 0002.

> **Carried over** from Vaikhari (spec 014, `rsoman/vaikhari-ai` at `6be70fb`, branch
> `harness-v1-agents`) unchanged in substance; only the numbering changed (spec 014 to 002, plan 014 to
> 002, ADR 0006 to 0002). Vaikhari paths and names below describe the first project, not the harness.
> How they map under ADR 0001 is in `docs/harness-v1-mapping.md`.

## Goal

The owner hands a feature or a bug to a small AI team and gets back a pull request that is tested,
reviewed and explained, ready for the owner to merge. Each member of the team has one job: a product owner
writes the spec, a designer draws the screens, an engineer builds test first, a lead engineer
reviews, and QA checks that it works. The owner decides at a few gates and has the last word on any
disagreement. Every PR is measured, so AI-built and hand-built work can be compared and the team
improved over time. A knowledge base always describes the whole product and system as they are
today, so any stakeholder can find out what Vaikhari does and how it is built without reading
tickets.

## Who it is for

The owner, working alone, 10 to 15 hours a week. The team must save the owner's time without hiding what it
did: the owner reads ACs, designs, disputes and walkthroughs, not every line.

## Out of scope

- The one-off backfill of old PRs and the metrics dashboard (another thread).
- Rule files for spec writing and QA (a docs PR after v1). The spec and plan templates are updated here.
- Work in the project's owner-only areas. The team refuses it. A project names none by default, so
  the team writes all the code; Vaikhari names its AI core (prompts, LLM output models, retrieval,
  graders, tutor guardrails) as a learning goal. (Owner review, 2026-12-07.)
- Metrics in a database (M2). A separate harness repository (later).
- A published documentation website. The knowledge base is read on GitHub for now; a site is new
  tech and needs its own decision record.

## Journeys

1. **Raise a requirement.** The owner types a rough line. The product owner asks a few questions,
   points out possible duplicates, shows the issue and creates it once the owner agrees. The owner
   labels it ready.
2. **Approve what will be built.** The product owner turns the issue into a spec with numbered ACs,
   each saying where it came from. Where a decision is open it asks first. The owner approves the
   ACs.
3. **Approve the screens** (screen changes only). The designer draws every state of each screen
   from the approved visual language. The owner comments on the designs until satisfied, then
   approves.
4. **Watch it built.** The engineer writes a technical plan and failing tests for every AC. The lead
   engineer checks the tests against the ACs before any code, and the owner sees one table: AC,
   tests, verdict. Then the engineer writes the code.
5. **Settle findings.** Review and QA report findings. The engineer fixes or rejects each with
   evidence. Rejections come to the owner, who upholds or dismisses them. The loop has a hard
   limit and stops early if it goes round in circles.
6. **Merge.** The owner reads a walkthrough of the change, functional and technical, mapped to the
   ACs, and merges. Nobody else can merge.
7. **Report a bug.** The bug is tied to the AC it breaks, reproduced by a failing test, then fixed
   like a feature. A bug that breaks no AC is a missing requirement and goes back to the spec.
8. **Know the product.** Any stakeholder opens the knowledge base and reads, per capability, what
   the product does today and how the system delivers it, with links to the changes that shaped it.
   Each change updates it in the same PR, so it never falls behind.
9. **Improve the team.** Weekly, the owner runs one command and gets a metrics file: how each PR
   went, what it cost in tokens, and how much was rework.

## Acceptance criteria

Sources: owner decisions of 2026-12-05 and 2026-12-06 recorded in vaikhari-ai PR #59 (see Decisions), ADR 0002.
The technical plan breaks each AC into numbered checks.

### Requirements and spec

- **AC1** The owner can raise a feature or bug in a short Q&A. Possible duplicates are named before
  drafting, and nothing is created until the owner accepts the shown draft.
- **AC2** Feature and bug forms ask for the fields a good issue needs and require the essential ones.
- **AC3** From a ready issue, the product owner writes a spec with goal, out of scope, journeys,
  assumptions and numbered ACs (positive, negative, edge), each naming its source, and opens it for
  the owner's approval.
- **AC4** When the issue leaves a decision open, the product owner asks numbered questions with a
  recommended answer instead of writing the spec. It never asks what the issue already answers, and
  names any conflict with an accepted decision record.
- **AC5** An issue that needs owner-only work is refused with the reason.

### Design

- **AC6** For a spec that changes screens, the designer draws the default, loading, empty and error
  states and every state the ACs name, on mobile and desktop (tablet only where the layout
  differs), using only the approved visual language. The approved version is pinned in the spec.
  Specs without screen changes skip this step.
- **AC7** The owner revises a design by commenting on it; there is no limit on rounds.

### Build

- **AC8** Nothing is built until the owner approves the ACs, and the design when screens change.
- **AC9** Before any code, the engineer writes a technical plan and failing tests that cover every
  AC. A new architecture decision stops the work for the owner.
- **AC10** Failing tests are checked automatically to fail for the right reason before anyone
  reviews them.
- **AC11** The lead engineer reviews the tests against the ACs before any code and shows a coverage
  table per AC.
- **AC12** Once reviewed, tests cannot be changed or deleted without the owner's permission; new
  tests may be added. A test the engineer thinks is wrong becomes a dispute for the owner.
- **AC13** Code is committed in steps that name the ACs they deliver. A change over about 400 lines
  comes with a proposed split.

### Review and QA

- **AC14** The lead engineer's review gives each finding an id and a confidence, lists at most 5
  non-blocking findings, blocks a change that breaks an accepted decision record, and suggests a
  simpler design where one clearly exists.
- **AC15** QA signs off each AC with evidence, tests likely failures beyond the spec with exact
  repros, and changes no file.
- **AC16** Re-reviews and re-tests look only at what changed. A new finding on untouched code does
  not block unless it is a real bug or a security hole.

### Findings loop

- **AC17** The engineer answers every finding: accept, defer (non-blocking only, with a follow-up
  issue), or reject with evidence.
- **AC18** Rejected findings go straight to the owner, who upholds or dismisses each. Accepted
  findings are fixed meanwhile; an open dispute stops the PR from being marked ready.
- **AC19** A finding blocks only with evidence: one with no rule, AC or decision record cited, a bug
  claim with no repro, or low confidence is shown as non-blocking, with the reason.
- **AC20** An accepted bug finding counts as fixed only when a test that failed before the fix
  passes after it.
- **AC21** After two fix rounds, or earlier if a fix undoes an earlier fix or a fixed finding comes
  back, the loop stops and lists what is open. The owner can grant one more round at a time.
- **AC22** All findings and their status are kept in one record on the PR that only the harness
  changes; an invalid change is refused.
- **AC42** The owner can make a finding blocking with one command on the PR, for example one shown
  as non-blocking for low confidence or because it was on untouched code. The finding is then
  shown as blocking, raised by the owner, and goes through the loop like any blocking finding. The
  same command from anyone else changes nothing and gets a reply saying only the owner can use it.
  A finding that is already resolved or dismissed cannot be made blocking this way; the owner
  raises a new finding instead. An unknown id gets a reply listing the open ids.

### Walkthrough and merge

- **AC23** Every AI-built PR gets a walkthrough of every changed file, functional and technical,
  mapped to the ACs, with a copy in the owner's learning folder. A PR cannot be marked ready unless
  the walkthrough matches its latest code.
- **AC24** Only the owner can pass a gate or merge: gate commands from anyone else are ignored, and
  no team member can merge.

### Bugs

- **AC25** A bug report is first tied to the spec and AC it breaks; one that breaks no AC goes back
  to the product owner as a spec change.
- **AC26** A bug is reproduced by a failing test, checked by the lead engineer, before any fix. It
  then goes through review, QA and merge like a feature.

### Control and safety

- **AC27** The owner can run any single step, or run all steps up to the next gate, which says what
  the owner needs to do. Closed PRs and refused issues run nothing.
- **AC28** A command naming an unknown finding changes nothing and replies with the open ones.
- **AC29** Each team member can change only its own area. No team member can change the harness,
  its settings or the project rules. When in doubt the harness blocks.
- **AC30** (v1.1) The pipeline starts when the owner labels an issue ready, runs one feature at a
  time, and can be switched off with one setting.

### Metrics

- **AC31** Every team run records who ran, which step and round, which harness version, turns,
  time, tokens and estimated cost.
- **AC32** The weekly metrics file has one row per PR: who built it, lead time, size, findings and
  how they were judged, disputes, fix rounds, CI first pass, escaped defects, human catches, tokens
  per role, per step and per AC, and rework tokens.
- **AC33** The metrics run fails with a clear message, leaving the old file in place, when GitHub
  access is missing, refused or rate limited, or a PR is marked as both AI- and hand-built.
- **AC34** The metrics run lists kinds of finding seen on 3 or more PRs, for the monthly clean-up.
- **AC43** Every team run also records the model provider, the models used, the exact command
  and prompt it ran, and when it started and ended, so runs can be compared across models and
  providers. A run on any provider records the same fields.
- **AC44** Every team run keeps its full transcript, with values that look like secrets masked, for
  at least 90 days, and its run record says where to find it. A transcript is never posted as a PR
  comment. A run whose transcript cannot be saved still records the run and says the transcript is
  missing.
- **AC45** One command exports a project's run records and findings as JSON Lines, one line per
  run and one per finding, including the owner's judgements (valid, invalid, made blocking,
  upheld, dismissed), so evals and dashboards can read them without GitHub. It only reads from
  GitHub. A PR with no records adds no lines, and a malformed record is skipped and counted, never
  guessed.

### Projects and writing

- **AC35** Each project keeps its own settings and metrics; the harness never mixes data from two
  projects and stops clearly when a project's settings are missing.
- **AC36** Each team member writes in the language of its role: specs functional and plain,
  technical detail in plans and PRs, walkthroughs both, findings short and evidenced. The reviewer
  flags padding.
- **AC37** (v1.1) Built screens are checked automatically against the design rules, and against the
  approved design by QA, with differences reported as findings.

### Knowledge base (v1.1)

- **AC38** One place describes the whole product as it is today: for each capability, its purpose,
  journeys and current ACs, with links to the specs that changed it. It reads without the code.
- **AC39** One place describes how the system is built today: architecture, main parts, data and
  decisions. The API reference and the map from each AC to its tests are generated from the code,
  never written by hand.
- **AC40** A spec change updates the product description, and a code change updates the system
  description, in the same PR. A PR that leaves either out of date cannot be marked ready.
- **AC41** All specs merged before v1.1 are folded into the product description once, and the owner
  approves the result.

## Delivery

- v1 by 13 Dec: the team, commands, safety limits, findings loop and metrics, run by hand.
- v1.1 by 20 Dec: automation from GitHub, the designer, the design checks and the knowledge base.
- After M1: the design-check rubric, agreed with the owner in a Q&A.
- M2: benchmark features replayed on each harness version to compare cost at equal quality.

## Decisions

- Five role agents with handoffs through files; Sonnet on Pro for all (owner, 2026-12-05).
- The owner approves ACs, not Gherkin, for all work including the owner's own (owner, 2026-12-05).
- Requirements intake through forms and a Q&A, created only with the owner's OK (owner, 2026-12-05).
- Bugs get a command, not an agent; reproduce first (owner, 2026-12-05).
- Designs stay in the claude.ai canvas; separate design gate; visual-language record approved first;
  states and sizes as AC6; no round cap (owner, 2026-12-05 and 2026-12-06).
- Test review before code, frozen tests, red check, stubs allowed (owner, 2026-12-06).
- Review, QA and triage rules as AC14 to AC21; walkthrough is a hard gate (owner, 2026-12-06).
- Deterministic loop: script-kept record, evidence rule, bugs become tests, oscillation stop,
  monthly ratchet; Claude builds it with a walkthrough (owner, 2026-12-06).
- Project data stays per project (owner, 2026-12-06).
- Knowledge base in the repository, kept current by the gates; drift blocks; existing specs folded
  in once; written for any stakeholder (owner, 2026-12-06).
- Each role writes in its own register; clarity, correctness, consistency; quality over quantity
  (owner, 2026-12-06).
