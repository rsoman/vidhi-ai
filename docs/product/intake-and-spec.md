# Requirements and specs

Turning a rough idea, or a requirements document, into issues, and an issue into approved acceptance criteria.

## Users

The project owner, who approves at the gates and merges; later, other approvers the project names.

## Journeys

- **Raise a requirement.** The owner types a rough line. The product owner names possible duplicates and says what it already knows, then asks one question at a time, each with a recommended answer, until nothing is open or the owner says that is enough. It shows the understanding it reached and the draft issue, and creates it once the owner agrees. The owner can ask for the short Q&A instead. The owner labels it ready. ([spec 005 journeys 1 and 2](../../specs/005-requirement-interview-and-cross-spec-check.md#journeys))
- **Start from a requirements document (optional).** For a new project or a large feature in an existing one, the owner puts a Markdown document, such as a PRD, in the project's requirements folder and runs the requirements step. The product owner proposes the issues it implies, in order and with dependencies, each tied to its section, and lists what it did not turn into an issue. The owner approves the list in one gate; the issues are created and the document's sections get ids in a PR. Later, the specs and product pages describe the product; the document is not kept in sync. ([spec 015 journeys 1 to 4](../../specs/015-issues-from-a-requirements-document.md#journeys))
- **Check against what exists.** When the issue becomes a spec, the product owner compares it with every spec and product page and asks, in one round, about contradictions, blind spots and possible enhancements before writing. ([spec 005 journey 3](../../specs/005-requirement-interview-and-cross-spec-check.md#journeys))
- **Approve what will be built.** The product owner turns the issue into a spec with numbered ACs, each saying where it came from. Where a decision is open it asks first. The owner approves the ACs. ([spec 002 journey 2](../../specs/002-harness-v1.md#journeys))
- **One requirement at a time, checked before approval.** When the owner's line holds several requirements, the product owner proposes one issue for each. Each spec is checked for format problems before its PR opens, its criteria can only be read one way, and its failures are specified, so the owner approves it once. ([spec 017](../../specs/017-spec-check.md#journeys), [018](../../specs/018-criteria-that-read-one-way.md#journeys), [019](../../specs/019-one-requirement-at-a-time.md#journeys) journeys)

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| SPEC-2 | Feature and bug forms ask for the fields a good issue needs and require the essential ones. | [spec 002 AC2](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| SPEC-3 | From a ready issue, the product owner writes a spec with goal, out of scope, journeys, assumptions and numbered ACs (positive, negative, edge), each naming its source, and opens it for the owner's approval. | [spec 002 AC3](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| SPEC-4 | When the issue leaves a decision open, the product owner asks numbered questions with a recommended answer instead of writing the spec. It never asks what the issue already answers, and names any conflict with an accepted decision record. | [spec 002 AC4](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| SPEC-5 | An issue that needs owner-only work is refused with the reason. | [spec 002 AC5](../../specs/002-harness-v1.md#acceptance-criteria) | planned |
| SPEC-6 | Before its first question, the product owner reads the project's specs, product pages, decision records and open issues, names possible duplicates, says what it already knows and how many open decisions it sees. | [spec 005 AC1](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-7 | It asks one question at a time, each with a recommended answer and a one-line reason, and never asks what the owner's line, an earlier answer or the project's documents already answer. | [spec 005 AC2](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-8 | It asks a question only when everything that question depends on is already answered. | [spec 005 AC3](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-9 | The interview covers who and why, what they do and see, what must not happen, failures and edge cases, out of scope, and how the owner will know it works. | [spec 005 AC4](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-10 | The interview ends when nothing is open or when the owner says that is enough; open decisions and assumptions then go into the issue. | [spec 005 AC5](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-11 | A question that needs something to look at is recorded as a decision for the design step, not asked in words. | [spec 005 AC6](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-12 | Before the draft issue, the product owner shows each decision with the owner's answer; the issue holds that list, and nothing is created until the owner accepts the draft. | [spec 005 AC7](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-13 | The deep interview is the default; the owner can ask for the short Q&A instead. | [spec 005 AC8](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-14 | Before writing a spec, the product owner compares the requirement with every spec and product page and names each overlap and contradiction, with the spec and AC. | [spec 005 AC9](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-15 | A contradiction with an approved AC stops the spec until the owner answers; an overlap is pointed to, not restated. | [spec 005 AC10](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-16 | Blind spots (bad input, missing access, another user's data, upstream failure, empty, longest, repeats, boundaries) are listed as questions with a recommended answer. | [spec 005 AC11](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-17 | At most three enhancements beyond the ask are offered as optional questions; one becomes an AC only on the owner's yes, otherwise it is listed as offered and not taken. | [spec 005 AC12](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-18 | Contradictions, blind spots, enhancements and gaps go out in one round of numbered questions; a second round only when answers open new gaps. | [spec 005 AC13](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-19 | Every spec PR shows what was compared and what was found, saying so when nothing was. | [spec 005 AC14](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-20 | A spec that changes an approved AC names the AC it replaces, and the product page keeps the old wording in its history. | [spec 005 AC15](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-21 | A project with no specs yet gets the check too, and the spec PR says there was nothing to compare. | [spec 005 AC16](../../specs/005-requirement-interview-and-cross-spec-check.md#acceptance-criteria) | built |
| SPEC-22 | A documented requirement, for a new project or a large feature, has a step of its own, separate from the issue step for single tickets and from the spec step. | [spec 015 AC1](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-23 | A project keeps its requirements documents as Markdown files in one requirements folder, apart from the product pages. | [spec 015 AC2](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-24 | Only Markdown is read; any other file is refused with the reason, before anything is read. | [spec 015 AC3](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-25 | A document outside the requirements folder is copied there only on the owner's yes. | [spec 015 AC4](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-26 | Every section of the document is accounted for: proposed issues, already covered (with the issue or spec), context only, or an open question. | [spec 015 AC5](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-27 | Each proposed issue shows title, summary, source section, order and dependencies. | [spec 015 AC6](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-28 | Contradictions inside the document or with an approved AC are named and asked at the gate, never settled silently. | [spec 015 AC7](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-29 | An item in the project's owner-only areas is marked as needing the owner. | [spec 015 AC8](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-30 | More than 15 proposed issues are split by the product owner into parts of at most 15, in dependency order, each its own gate. | [spec 015 AC9](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-31 | A document with no requirements gives no issues, and the product owner says so. | [spec 015 AC10](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-32 | The owner approves, edits, merges, splits or drops items in one gate; nothing is created before the owner's yes. | [spec 015 AC11](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-33 | Approved issues are created one at a time with a pause, each naming its source section, order and dependencies. | [spec 015 AC12](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-34 | The same run opens one PR that gives each section a stable id and records which issues came from it; the team makes no other change to the document. | [spec 015 AC13](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-35 | The issue interview can run on an existing issue, skips what the document answers, and updates that issue. | [spec 015 AC14](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-36 | A later run proposes issues only for sections with none yet, and names covered sections whose text changed. | [spec 015 AC15](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-37 | No section ever gets its issues created twice; a run with no new sections proposes nothing. | [spec 015 AC16](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-38 | A project without a requirements document works as before; nothing asks for one. | [spec 015 AC17](../../specs/015-issues-from-a-requirements-document.md#acceptance-criteria) | planned |
| SPEC-39 | The product owner runs the spec check before opening a spec PR, and in every project the same check runs on every GitHub PR that adds or changes a spec. | [spec 017 AC1, AC2](../../specs/017-spec-check.md#acceptance-criteria) | planned |
| SPEC-40 | The check reports missing sections, badly numbered or badly formed criteria, criteria with no source, no plan-review statement, open decisions and em dashes. | [spec 017 AC3 to AC9](../../specs/017-spec-check.md#acceptance-criteria) | planned |
| SPEC-41 | The check reports all problems together, each with its line and the fix; older specs a PR leaves alone are not checked. | [spec 017 AC10 to AC12](../../specs/017-spec-check.md#acceptance-criteria) | planned |
| SPEC-42 | Each criterion states one behaviour (who acts, what they do, what they observe), with numbers or exact text instead of vague words; one that cannot be a scenario says so with its reason. | [spec 018 AC1 to AC3](../../specs/018-criteria-that-read-one-way.md#acceptance-criteria) | planned |
| SPEC-43 | Each input, setting or access a feature depends on has criteria for when a problem is caught, what the message says, and reporting problems together. | [spec 018 AC4 to AC6](../../specs/018-criteria-that-read-one-way.md#acceptance-criteria) | planned |
| SPEC-44 | Specs use the glossary's words with its meanings; a new term is added to the glossary in the same PR, which a project without one then starts. | [spec 018 AC7 to AC9](../../specs/018-criteria-that-read-one-way.md#acceptance-criteria) | planned |
| SPEC-45 | New specs start from a template that states whether a plan review is needed. | [spec 018 AC10](../../specs/018-criteria-that-read-one-way.md#acceptance-criteria) | planned |
| SPEC-46 | An owner's line with several separate requirements becomes one proposed issue each, in order and with dependencies; the owner can merge, split or drop them, and nothing is created before the owner's yes. | [spec 019 AC1 to AC5](../../specs/019-one-requirement-at-a-time.md#acceptance-criteria) | planned |
| SPEC-47 | An issue that would need more than 12 criteria, touch more than one capability page, or hold more than one goal gets a proposed split at the spec step; kept whole, the spec says why. | [spec 019 AC6 to AC8](../../specs/019-one-requirement-at-a-time.md#acceptance-criteria) | planned |

## History

| Id | Former wording | Source | Replaced by | When |
|---|---|---|---|---|
| SPEC-1 | The owner can raise a feature or bug in a short Q&A. Possible duplicates are named before drafting, and nothing is created until the owner accepts the shown draft. | [spec 002 AC1](../../specs/002-harness-v1.md#acceptance-criteria) | SPEC-6 to SPEC-13 (deep interview, short Q&A on request) | spec 005, approved 2026-12-15 |
