# 015: Issues from a requirements document

- **Status:** approved (owner, PR #57); not built yet (issue #56)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari moves onto the harness)
- **Technical plan:** `docs/plans/015-issues-from-a-requirements-document.md` (written after the
  ACs are approved)
- **Source:** issue #56, the owner's decisions of 2026-12-15 recorded there and in the spec PR,
  spec 002 AC1 to AC5, spec 005, spec 006.

## Goal

When the owner has a large requirement written down, such as a PRD for a new project or a document
for a big new feature in an existing one, the product owner reads it and proposes the issues it
implies, in order and with their dependencies, each tied to the part of the document it comes from.
The owner approves the list in one gate instead of typing each requirement from scratch. The issue
step stays the way in for a single ticket; this step is the way in for a documented requirement.

## Who it is for

- **The owner** of a project, new or existing, who has a requirement written down and wants to start
  from it rather than from one rough line at a time.
- **The product owner** of the team, which uses the document as a source in each later interview.

A project without a document is not affected: the step is optional (owner, 2026-12-15).

## Out of scope

- Keeping the document in step with later development (owner, 2026-12-15, spec PR: not needed,
  because the specs and product pages describe the product anyway). Once its issues exist, the
  document is a record of what was asked for; specs and product pages are what the team builds
  against and keep current.
- Proposing changes to existing issues or specs when the document is edited later. A changed
  requirement becomes a new issue through the issue step, as for any other change (spec 006).
- Formats other than Markdown, such as PDF or Word (owner, 2026-12-15: later).
- Writing specs from the document. Each issue still becomes a spec through the spec step, one issue
  at a time (owner, 2026-12-15).
- Planning releases: putting issues into milestones or estimating them. The owner does that on
  GitHub.
- Several documents read together in one run. The owner runs the step once per document.

## Journeys

1. **Start from a document.** The owner puts the document in the project's requirements folder and
   runs the requirements step with it. The product owner reads all of it, compares it with the open
   issues and the specs, and shows a numbered list of proposed issues: title, one-line summary, the
   section it comes from, the order and what each depends on. It also shows what it did not turn
   into an issue, and why, and the questions the document leaves open.
2. **Approve the list.** The owner approves, edits, merges, splits or drops items in one
   conversation. When the owner says yes, the product owner creates the issues and opens one PR that
   marks each section of the document with a stable id and records which issues came from it. The
   owner reviews and merges that PR.
3. **Interview one issue.** When the owner picks up one of these issues, the product owner runs the
   normal interview on it. It does not ask what the document already answers, so the interview is
   shorter, and it updates that issue instead of creating a new one.
4. **Add to the document.** The owner adds sections to a document already read and runs the step
   again. The product owner proposes issues only for the sections that have none yet.
5. **No document.** The project never uses the step. Nothing asks for a document or warns about a
   missing one.

## Assumptions

- The owner writes the document. Apart from the ids and the record of issues in AC13, the team does
  not change it.
- One document can be long. The product owner reads all of it before proposing anything and never
  skips a section silently (AC6).
- The document may later say something the specs no longer do. That is expected: the specs and the
  product pages win.

## Acceptance criteria

Sources: issue #56 and the owner's decisions recorded there and in the spec PR (2026-12-15), spec
002 AC1 to AC5, spec 005, spec 006.

### The document

- **AC1** The step is a command of its own, named `requirements`, separate from the issue and spec
  steps: the issue step is for a single ticket, this step for a documented requirement, in a new
  project or for a large feature in an existing one. (issue #56 decision 1; owner, 2026-12-15, spec
  PR: name, and use for features in existing projects)
- **AC2** A project keeps its requirements documents in one folder, `docs/requirements/`, as Markdown
  files, apart from the product pages. (owner, 2026-12-15, spec PR)
- **AC3** The step reads Markdown only. Any other file is refused before anything is read, with a
  message that names the format and says only Markdown is read for now. (issue #56 decision 5)
- **AC4** When the document given is outside the requirements folder, the product owner offers to
  copy it there and goes on only on the owner's yes; on no, it stops and changes nothing. (issue #56
  decision 3)

### Proposing issues

- **AC5** Before proposing anything, the product owner reads the whole document, the open issues,
  the specs and the product pages. Every section of the document then appears in the result as one
  of: proposed issues, already covered (with the issue or spec and AC that covers it), context only
  (no issue needed), or an open question. Nothing is dropped without being listed. (issue #56
  proposed flow step 1)
- **AC6** Each proposed issue shows a title, a one-line summary, the section it comes from, its
  place in the proposed order, and the proposed issues or existing issues it depends on. (issue #56
  proposed flow step 1)
- **AC7** Where the document contradicts itself, or contradicts an approved AC, the product owner
  names both places and asks which holds, with a recommendation, at the same gate. It never picks
  one silently and never overrides an approved AC (spec 005 AC10). (spec 002 AC4, spec 005 AC9 and
  AC10)
- **AC8** An item in the project's owner-only areas is shown marked as owner-only and, if approved,
  its issue is marked as needing the owner, as spec 002 AC5 does for any such issue. (spec 002 AC5)
- **AC9** When the document implies more than 15 issues, the product owner splits the list into
  parts of at most 15 and proposes them one part at a time, each part its own gate. It splits in the
  proposed order, so that an item never comes in an earlier part than an item it depends on, and
  keeps the items of one section together where they fit. The owner can move items between parts at
  any gate. (owner, 2026-12-15, spec PR: 15 per part; the product owner splits)
- **AC10** A document with no requirements in it, for example only a vision statement, gives no
  proposed issues: the product owner says so, lists the sections as context only, and creates
  nothing. (edge case)

### The gate and creating issues

- **AC11** The owner can approve, edit, merge, split or drop any item, and change the order, in one
  conversation. The product owner shows the full list again after every change. Nothing is created
  until the owner says yes to the shown list; on no, nothing is created or changed. (issue #56
  proposed flow step 2, spec 002 AC1)
- **AC12** On yes, the product owner creates the approved issues one at a time with a pause between
  them, and reports each link. Each issue names the document and section it comes from, its order,
  and the issues it depends on. (issue #56 proposed flow step 3; the owner's rule that bulk GitHub
  writes are spaced out)
- **AC13** In the same run, the product owner opens one PR that gives each section of the document a
  short stable id and records, at the end of the document, which issues came from each section.
  Issues cite the section by that id, so renaming a heading does not break the link. This is the
  only change the team makes to the document. (owner, 2026-12-15, spec PR)

### Later runs and the issue interview

- **AC14** The issue interview works on an issue that already exists, when the owner names it. It
  does not ask what the document already answers, and it updates that issue instead of creating a
  new one. (issue #56 proposed flow step 3; spec 005 AC2 already forbids asking what the project's
  documents answer)
- **AC15** Running the step again on a document it has read before proposes issues only for
  sections that have none yet, through the gate of AC11. Sections that already have issues are
  listed as already covered and left alone, even when their text changed; the product owner says
  which of them changed, so the owner can raise a new issue if needed. (owner, 2026-12-15, spec PR:
  no sync; edge case)
- **AC16** Issues are never created twice for the same section, also when an earlier run stopped
  halfway through creating them. A run on a document with no new sections says so and proposes
  nothing. (edge case)

### Optional

- **AC17** A project without a requirements document works exactly as before: no step asks for one,
  and the health check does not warn about a missing one. (issue #56 decision 4)

### Changes to other specs

- **AC18** AC14 adds a second way into the issue interview of spec 005 journey 1, on an existing
  issue. Spec 005 AC1 to AC8 apply to it unchanged. No approved AC is replaced. (issue #56)

## Decisions

- Owner, 2026-12-15 (issue #56): a separate command; part of v0.2.0; the document lives in the
  repository; the step is optional; Markdown only for now.
- Owner, 2026-12-15 (spec PR): name `requirements` (also for a large feature in an existing
  project); folder `docs/requirements/`; at most 15 issues per gate, split by the product owner;
  stable section ids; no sync between the document and later development, because specs and product
  pages already describe the product.
- Name `feature` was considered and not taken: the issue step already sorts single tickets into
  feature or bug, so `feature` would name two different things.
