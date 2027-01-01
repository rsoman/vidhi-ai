# Rules

Generic rules for each role, language and framework, which a project can replace or extend.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Tune the rules.** The owner reads the generic rules, then replaces one with the project's own version, adds project points to another, or adds rules for a language or framework the harness does not cover. The project lists the languages and frameworks it uses (its stack), and only their rules load. Before running anything, the owner can see exactly which rules each team member will follow. ([spec 001 journey 2](../../specs/001-adopt-the-harness.md#journeys))

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| 2026-12-21 | The readable-code rule now asks for simple code with no over-engineering: one plain flow per function (get inputs, check, do the work, check the result, return, handle errors), simple names, a short plain-word docstring, and comments only where a line is not obvious, with no jargon. It no longer asks every non-trivial function to explain how, step by step. | owner's decision (PR 115 review) |
| 2027-01-01 | The harness also ships generic rules for TypeScript, for Vue and for NestJS. Each loads on its own, so a project can pair Vue with another backend or NestJS with another front end. They say how code is written, split into modules, changed with little rework, kept fast and tested, with principles for security, sign-in and the data layer, and they leave product choices such as the sign-in method or the store style to the project. | owner's decision (issue 213) | built |
| RULE-1 | The harness ships generic rules for each role, for writing, for testing and review, and for Python and for TypeScript with React. | [spec 001 AC5](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| RULE-2 | A project can replace a generic rule with its own, add project points to a generic rule, or add a rule for a language or framework the harness does not cover. Only the rules for the languages and frameworks the project lists (its stack) apply. | [spec 001 AC6](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| RULE-3 | A project that both replaces and adds to the same rule is stopped with a message naming the rule, rather than the harness guessing which wins. | [spec 001 AC7](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| RULE-4 | The owner can list the exact rules a team member will follow in that project, with where each came from, before running anything. | [spec 001 AC8](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| RULE-5 | Rules that must hold in every agent run, such as the writing register, apply to every agent run without being asked for, and never to the owner's own sessions. | [spec 001 AC9](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| RULE-6 | Every team run records the harness version and which rules it used, so metrics compare runs under the same harness and rules. | [spec 001 AC10](../../specs/001-adopt-the-harness.md#acceptance-criteria) | built |
| RULE-7 | Each team member writes in the language of its role: specs functional and plain, technical detail in plans and PRs, walkthroughs both, findings short and evidenced. The reviewer flags padding. | [spec 002 AC36](../../specs/002-harness-v1.md#acceptance-criteria) | built |
| RULE-8 | Every project has written design rules, each blocking or noted, and Python and TypeScript with React add design guidance of their own. | [spec 082 AC1, AC3](../../specs/082-plans-follow-written-design-rules.md#acceptance-criteria) | built |
| RULE-9 | A technology with no rules does not stop work: the plan and the health check say it has none. A new technology needs only its rule file and its name in the settings. | [spec 082 AC5, AC6](../../specs/082-plans-follow-written-design-rules.md#acceptance-criteria) | built |
| RULE-10 | The owner makes a design correction a rule by posting `/add-rule`; the team suggests the line. The harness opens a small pull request that only adds it as a blocking rule, and it counts once merged. While such a pull request is open, a second rule for the same file is refused, so that the two never conflict. | [spec 082 AC9 to AC13](../../specs/082-plans-follow-written-design-rules.md#acceptance-criteria) | built |
| RULE-11 | Work run by hand follows the same design rules. | [spec 082 AC14](../../specs/082-plans-follow-written-design-rules.md#acceptance-criteria) | built |
| RULE-12 | Every project has rules for what a test proves, safe change and speed work, access to records, and data and outside services. Python and TypeScript with React add their own points. | owner's decision (PR 364) | built |

## History

| Date | Change | Source |
|---|---|---|
| 2027-01-01 | New generic rule `core/data.md` (transactions, database checks, paging, indexes, timeouts). Testing, code style, architecture and security gain rules on mocks, refactoring, speed work, loading and record access. Python and React gain points of their own. | owner's decision (PR 364); rule texts only |
| 2027-01-01 | New generic rules for TypeScript, Vue and NestJS, written from the owner's answers and checked against each technology's own documentation. | owner's decision (issue 213); spec and plan waived by the owner because only rule texts change |
| 2026-12-15 | The review rule gains a check on cost over growing data (time and space judged from the code, the assumed size stated, non-blocking unless the spec has a performance criterion). The Python rule now names the checks CI runs: at most 5 positional arguments, a 300-line file limit with listed exceptions, and warnings as errors. | owner's decision; [plan package-layers](../plans/package-layers.md) |
| 2026-12-15 | New generic rule `core/architecture.md`: code in layers, one adapter per outside system, the layer direction checked in CI, an architecture page kept current. Python and TypeScript rules say how each stack enforces it; the review rule checks it. The readable-code rule now asks for plain-word explanations and no spec, AC, plan or ADR numbers in comments. | owner's decision; [ADR 0006](../adr/0006-package-layers-and-import-check.md) |
