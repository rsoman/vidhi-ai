# 014: An independent architecture review of the whole codebase

- **Status:** built in the PR that closes issue #47; not yet run on GitHub
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari moves onto the harness)
- **Technical plan:** `docs/plans/014-architecture-review.md` (written after the ACs are approved)
- **Source:** issue #47, the owner's decision of 2026-12-15, ADR 0006.

## Goal

Every so often, an independent reviewer reads the whole codebase, not one change, and tells the
owner whether it is still well built: whether the code sits where the project's architecture says
it should, where it has drifted, and what to fix first. A review of one pull request cannot see
this, because each change can look fine while the whole drifts.

## Who it is for

- **The owner**, who wants to know the codebase is sound without reading all of it, and wants the
  problems ranked so they can decide what to fix and when.
- **The team**, who get the findings as work items before the drift grows.

## Out of scope

- Fixing anything. The review changes no code and opens no pull request.
- Blocking merges or releases. The review advises; the owner decides (see AC14).
- A new team role. The lead engineer, who already reviews every pull request, does this review
  too, with the whole codebase in front of it.
- Checks a tool can run on every pull request (the layer direction, sizes, complexity). Those are
  in the project's checks; this review reads their results.

## Journeys

1. **Ask.** The owner asks for an architecture review of the project, whenever they want.
2. **Be reminded.** When enough pull requests have merged since the last review, or a release is
   being prepared, the harness reminds the owner that a review is due.
3. **Read the report.** The review posts one report: a verdict first, then what each part of the
   code is for and where it belongs, the problems ranked biggest first with the evidence for each,
   and what has changed since the last review.
4. **Decide.** The owner picks the findings to act on. Each one they pick becomes its own issue,
   linked to the report.
5. **Next time.** The next review says which earlier findings are fixed, which still stand, and what
   is new.

## Assumptions

- The project has an architecture page and the architecture rule (ADR 0006). A project without the
  page still gets a review; the missing page is its first finding (AC6).
- A review reads a lot and costs more than a pull request review. It runs when asked or reminded,
  not on every change.

## Acceptance criteria

Sources: issue #47, the owner's decision of 2026-12-15, ADR 0006. Questions for the owner are
marked **Owner decision**, with the recommended answer written into the AC.

### Running it

- **AC1** An approver can start an architecture review of the project at any time. Anyone else
  who tries is refused, and the refusal says only approvers can start one. (issue #47)
- **AC2** **Owner decision.** The lead engineer does the review, in the same independent,
  read-only way it reviews pull requests. No new role. (spec 012's decision on roles)
- **AC3** The review changes no file, branch or setting. Its only outputs are the report and, when
  the owner asks, issues made from it. (issue #47)
- **AC4** **Owner decision.** The harness reminds the owner that a review is due when 10 pull
  requests have merged since the last one, or when a release is being prepared and no review has
  run since the previous release. The project can change the 10. The reminder is one comment, not
  repeated until another 10 merge. (issue #47: "at each release or milestone, and perhaps after N
  merged PRs")

### What it checks

- **AC5** The review reads every source file of the project, and checks it against the project's
  architecture page, the architecture rule, the stack rules and the accepted decision records.
  (issue #47, ADR 0006)
- **AC6** A project with no architecture page gets a review anyway. Its first finding is that the
  page is missing, and the report includes a draft of the page from what the code does today.
  (ADR 0006: the architecture page)
- **AC7** The review reads the results of the project's own checks (layer direction, sizes,
  complexity) on the default branch and reports them. It does not repeat what those checks
  already report line by line. (rules/core/review.md: do not repeat the linters)
- **AC8** When the codebase is too large to read in one run, the review says exactly which parts it
  read and which it did not. It never reports the whole codebase as reviewed when it is not.
  (always-on rule: never invent)

### The report

- **AC9** The report opens with a verdict in one or two sentences: is the codebase sound, and if
  not, the single biggest problem. (owner's request of 2026-12-15: verdict first)
- **AC10** The report lists each module or folder with what it is for, in plain words, and the
  layer it belongs to, and marks the ones that mix layers. (issue #47)
- **AC11** Findings are ranked biggest first. Each names the files involved, cites the rule or
  decision record it breaks, gives the evidence (for example a count, an import, a duplicated
  passage) and a confidence, and says what fixing it would take, roughly. A finding with no
  evidence is not reported. (rules/core/review.md, the lead engineer's rules)
- **AC12** The report says what the codebase does well that the fixes should keep, in at most a few
  lines, so a restructure does not throw it away. (the 2026-12-15 review)
- **AC13** From the second review on, the report says which earlier findings are fixed, which
  still stand, and which are new. (journey 5)

### What happens next

- **AC14** **Owner decision.** The report is advice. It blocks no merge and no release. (issue #47)
- **AC15** The owner can turn any finding into its own issue from the report, in one step; the
  issue links back to the report and quotes the finding. Findings the owner does not pick stay in
  the report and are checked again next time (AC13). (journey 4)
- **AC16** Each review leaves a run record with its cost and duration, like every other team run,
  so the owner sees what reviews cost. (spec 002 AC31)
- **AC17** If the review fails part way (a limit hit, the model unavailable), it posts no partial
  report as if it were complete: it says it did not finish and why. (spec 004's rule for an
  unfinished review)

## Decisions

- [ADR 0006](../docs/adr/0006-package-layers-and-import-check.md): layers, the architecture rule
  and the architecture page this review checks against.
- [ADR 0002](../docs/adr/0002-ai-delivery-harness.md): role agents and human gates.
- Owner decision, 2026-12-15: build this in v0.2.0, spec now (issue #47).
