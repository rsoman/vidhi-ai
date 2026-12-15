# 015: Backlog from a requirements document, kept in sync

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari moves onto the harness)
- **Technical plan:** `docs/plans/015-backlog-from-a-requirements-document.md` (written after the
  ACs are approved)
- **Source:** issue #56, the owner's decisions of 2026-12-15 recorded there, spec 002 AC1 to AC5,
  spec 005, spec 006.

## Goal

A project that starts with a requirements document, such as a PRD, gets its first backlog from it.
The product owner reads the document and proposes the issues it implies, in order and with their
dependencies, each tied to the part of the document it comes from. The owner approves the list in
one gate instead of typing each requirement from scratch. From then on the product owner keeps the
document and the backlog in step as specs are written and as the document changes.

## Who it is for

- **The owner** of a project that begins with a written description of the product, who wants to
  start from it rather than from one rough line at a time.
- **The product owner** of the team, which uses the document as a source for every later interview
  and spec.

A project without a document is not affected: the step is optional (owner, 2026-12-15).

## Out of scope

- Formats other than Markdown, such as PDF or Word (owner, 2026-12-15: later).
- Writing specs from the document. Each issue still becomes a spec through the spec step, one issue
  at a time (owner, 2026-12-15: spec stays one issue at a time).
- Planning releases: putting issues into milestones or estimating them. The owner does that on
  GitHub.
- Detecting a document change automatically on GitHub, for example with a workflow. Detection
  happens when the product owner next works on the project (AC20).
- Editing approved specs to match a changed document. A changed requirement becomes a new issue, as
  for any other change to an approved decision (spec 005 AC10, spec 006).
- Several documents read together in one run. The owner can run the step once per document.

## Journeys

1. **Start from a document.** The owner puts the document in the project's requirements folder and
   runs the backlog step with it. The product owner reads all of it, compares it with the open
   issues and the specs, and shows a numbered list of proposed issues: title, one-line summary, the
   section it comes from, the order and what each depends on. It also shows what it did not turn
   into an issue, and why, and the questions the document leaves open.
2. **Approve the list.** The owner approves, edits, merges or drops items in one conversation. When
   the owner says yes, the product owner creates the issues and opens one PR that marks each section
   of the document with a stable id and records which issues came from it. The owner reviews and
   merges that PR.
3. **Interview one issue.** When the owner picks up one of these issues, the product owner runs the
   normal interview on it. It does not ask what the document already answers, so the interview is
   shorter, and it updates that issue instead of creating a new one.
4. **A spec departs from the document.** The owner's answers while writing a spec change or add to
   what the document says. The spec PR updates that section of the document to match, so the owner
   approves both together.
5. **The document changes.** The owner edits the document. The next time the product owner works on
   the project, it notices and says so. The owner runs the backlog step again, and the product owner
   shows what changed and proposes new issues, changes to open issues, and issues to close.
6. **No document.** The project never uses the step. Nothing asks for a document or warns about a
   missing one.

## Assumptions

- The owner writes or edits the document; the product owner changes it only through a PR the owner
  reviews (journeys 2, 4 and 5). The issue interview runs with the owner present and opens no PR, so
  a change it implies reaches the document through the spec PR (AC15).
- One document can be long. The product owner reads all of it before proposing anything and never
  skips a section silently (AC6).
- The document and the specs can say different things for a while, between an owner's edit and the
  next backlog run. The specs and the product pages are what the team builds against; the document
  is the source of new and changed issues.

## Acceptance criteria

Sources: issue #56 and the owner's decisions recorded there (2026-12-15), spec 002 AC1 to AC5, spec
005, spec 006. Questions for the owner are marked **Owner decision** with the recommended answer
written into the AC.

### The document

- **AC1** **Owner decision.** The step is a command of its own, named `backlog`, separate from the
  issue and spec steps. (issue #56 decision 1; recommended name, because "intake" already describes
  the issue interview on the product pages, and the step both creates and later updates the
  backlog)
- **AC2** **Owner decision.** A project keeps its requirements documents in one folder,
  `docs/requirements/`, as Markdown files. The product pages are not used for this, because they
  describe what the product does today, and a requirements document describes what the owner wants.
  (issue #56 decision 3; recommended folder)
- **AC3** The step reads Markdown only. Any other file is refused before anything is read, with a
  message that names the format and says only Markdown is read for now. (issue #56 decision 5)
- **AC4** When the document given is outside the requirements folder, the product owner offers to
  copy it there and goes on only on the owner's yes; on no, it stops and changes nothing. (issue #56
  decision 3)
- **AC5** Only the product owner, of the team, may change a requirements document. (issue #56
  decision 3: keeping it in sync is the product owner's responsibility)

### Proposing the backlog

- **AC6** Before proposing anything, the product owner reads the whole document, the open issues,
  the specs and the product pages. Every section of the document then appears in the result as one
  of: proposed issues, already covered (with the issue or spec and AC that covers it), context only
  (no issue needed), or an open question. Nothing is dropped without being listed. (issue #56
  proposed flow step 1)
- **AC7** Each proposed issue shows a title, a one-line summary, the section it comes from, its
  place in the proposed order, and the proposed issues or existing issues it depends on. (issue #56
  proposed flow step 1)
- **AC8** Where the document contradicts itself, or contradicts an approved AC, the product owner
  names both places and asks which holds, with a recommendation, at the same gate. It never picks
  one silently and never overrides an approved AC (spec 005 AC10). (spec 002 AC4, spec 005 AC9 and
  AC10)
- **AC9** An item in the project's owner-only areas is shown marked as owner-only and, if approved,
  its issue is marked as needing the owner, as spec 002 AC5 does for any such issue. (spec 002 AC5)
- **AC10** **Owner decision.** When the document implies more than 15 issues, the product owner
  proposes them in parts of at most 15, in the document's order, each part its own gate, so one gate
  stays readable. (owner time is the scarcest resource, ADR 0002; recommended number)
- **AC11** A document with no requirements in it, for example only a vision statement, gives no
  proposed issues: the product owner says so, lists the sections as context only, and creates
  nothing. (edge case)

### The gate and creating issues

- **AC12** The owner can approve, edit, merge, split or drop any item, and change the order, in one
  conversation. The product owner shows the full list again after every change. Nothing is created
  until the owner says yes to the shown list; on no, nothing is created or changed. (issue #56
  proposed flow step 2, spec 002 AC1)
- **AC13** On yes, the product owner creates the approved issues one at a time with a pause between
  them, and reports each link. Each issue names the document and section it comes from, its order,
  and the issues it depends on. (issue #56 proposed flow step 3; the owner's rule that bulk GitHub
  writes are spaced out)
- **AC14** **Owner decision.** In the same run, the product owner opens one PR that gives each
  section of the document a short stable id and records, at the end of the document, which issues
  came from each section and when the document was last read in full. Issues cite the section by
  that id, so renaming a heading does not break the link. (issue #56 open design choice; recommended
  over linking to headings, which break when a heading is renamed)

### Keeping the document in sync

- **AC15** When the owner's answers while writing a spec change or add to what the document says,
  the spec PR updates that section of the document to match and lists each change in its body, so
  the owner approves both in the same review. (issue #56 decision 3)
- **AC16** The issue interview works on an issue that already exists, when the owner names it. It
  does not ask what the document already answers, and it updates that issue instead of creating a
  new one. (issue #56 proposed flow step 3; spec 005 AC2 already forbids asking what the project's
  documents answer)
- **AC17** When the owner runs the backlog step again on a document it has read before, the product
  owner shows only what changed since the last full read: new sections with proposed issues,
  changed sections with the issues and specs they touch, and removed sections. The gate of AC12
  applies. (issue #56 proposed flow step 4)
- **AC18** For a changed section, an open issue with no approved spec is proposed for an edit. A
  change to an approved spec is proposed as a new issue; the approved spec is never edited (spec
  005 AC10, spec 006). (issue #56 decision 3)
- **AC19** For a removed section, an open issue with no approved spec is proposed for closing. An
  issue with an approved spec, or work already built, is named and asked about, never closed or
  undone on the product owner's own decision. (edge case)
- **AC20** **Owner decision.** Whenever the product owner runs the issue or spec step, it checks
  whether a requirements document changed since its last full read. If one did, it says so and
  names the document, and goes on with its step; it does not start a backlog run itself. (issue #56
  open design choice; recommended over a GitHub workflow, which adds machinery for something the
  next product owner step catches anyway)
- **AC21** Running the step again on a document that has not changed since its last full read says
  so and proposes nothing. Issues are never created twice for the same section, also when an
  earlier run stopped halfway through creating them. (edge case)

### Optional

- **AC22** A project without a requirements document works exactly as before: no step asks for one,
  and the health check does not warn about a missing one. (issue #56 decision 4)

### Changes to other specs

- **AC23** AC16 adds a second way into the issue interview of spec 005 journey 1, on an existing
  issue. Spec 005 AC1 to AC8 apply to it unchanged. AC15 and AC20 add to what the spec step of spec
  002 AC3 and spec 005 AC9 do. No approved AC is replaced. (issue #56)

## Decisions

- Owner, 2026-12-15 (issue #56): a separate command; part of v0.2.0; the document lives in the
  repository and the product owner keeps it in sync; the step is optional; Markdown only for now.
- **Owner decision needed on AC1 (name).** Recommended `backlog`. Alternatives: `intake` (clashes
  with how the product pages describe the issue interview), `prd` (names one kind of document only).
- **Owner decision needed on AC2 (folder).** Recommended `docs/requirements/`. Alternative: inside
  `docs/product/`, which mixes what the owner wants with what the product does today, and the
  product pages' rule that every criterion comes from a spec AC would no longer hold.
- **Owner decision needed on AC10 (parts of 15).** A guess at what one gate can hold. Say if you
  want another number, or no limit.
- **Owner decision needed on AC14 (stable ids in the document).** Recommended: the product owner
  adds short ids and a trace list to the document, in a PR you review. Alternative: no changes to
  the document at the first run, and issues link to section headings, which break on a rename.
- **Owner decision needed on AC20 (how a change is noticed).** Recommended: the issue and spec steps
  notice and tell you; you start the backlog run. Alternatives: a GitHub workflow that comments on
  every PR that changes a document (more machinery), or nothing until you rerun by hand (the
  document drifts unnoticed).
