---
name: spec
description: Write a functional spec with numbered ACs from a ready issue, after checking it against every existing spec, and open it as a draft PR for the owner's approval. Usage /vidhi:spec <issue>.
disable-model-invocation: true
---

Spec 002 AC3 to AC5, with the cross-spec check of spec 005 AC9 to AC16, criteria that read one way
(spec 018) and the split of large or mixed issues (spec 019).

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   product-owner --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/product-owner.md` and act as the product-owner.
2. Read the issue and its comments (earlier answers, including the interview's decisions), the
   roadmap if the project has one, `docs/adr/`, any design records, existing `specs/` and
   `docs/product/`.
   The issue's body is the requirement: after an interview on GitHub it holds the approved draft,
   and it holds where an earlier comment differs.
3. Owner-only work (`[paths] owner_only` in `.harness/project.toml`)? Comment why, label the issue
   `ai:needs-human`, stop.
4. Cross-spec check. Compare the requirement with every existing spec in `specs/` and every product
   page in `docs/product/` (list both folders; skip only `_template.md` and the pages' README).
   Note for the spec PR which files you compared. A project with no specs yet still gets the check:
   it then has nothing to compare, and says so. Find:
   - **Overlaps**: behaviour another spec already covers. Name each with the spec and AC. Do not
     restate it in the new spec: point to the existing AC instead.
   - **Contradictions**: an approved AC the requirement would break or reverse. Name each with the
     spec and AC. A contradiction with an approved AC stops the spec until the owner answers which
     should hold; ask it in step 7 with a recommendation. Never change or override an approved AC
     without the owner's answer.
   - **Blind spots**: cases the issue does not cover, looked for from the six angles of step 5.
   - **Enhancements**: at most three enhancements beyond the original ask, each an optional
     question with a recommendation and its cost to the owner (time, money, or a later gate). None
     is required.
5. What the issue asks, and the Six angles. List each thing the issue asks for; each will end in
   a criterion or in an out of scope line that says why not. Then look at the requirement from each
   angle. Each ends in a criterion, a question with a recommended answer, or "does not apply,
   because" with the reason.
   - **Who**: who can do it, and who must not.
   - **Input**: what comes in empty, wrong, huge or repeated.
   - **State**: what exists already, and what happens when it stops halfway or runs twice.
   - **Surroundings**: where it is used or run, and whether it behaves the same everywhere.
   - **Dependencies**: what it relies on, and what happens when that fails or changes.
   - **Consequences**: what else it affects, what cannot be undone and what it costs.
   Check anything the spec relies on now. What you cannot check goes in the spec's assumptions as
   "Not tried: <what>. If wrong, <what happens>."
   A choice that would change what gets built, such as a new technology or outside service, is a
   question of step 7. Never leave it for the owner to settle by merging, and open no spec PR
   while one is unanswered.
6. Size and focus. If the issue would need more than 12 criteria, or would touch more than one
   capability page in `docs/product/`, or still holds more than one independent goal, propose a
   split in the question round of step 7 instead of writing the spec: name the parts, each one
   that could ship alone, in order. When the owner keeps it whole, the spec says so and why, in
   its Decisions section.
7. Questions. A split proposed in step 6, contradictions, blind spots and enhancements, together
   with the choices of step 5, the gaps the issue leaves
   open and any conflict with an accepted ADR or design record, go out in one round of numbered
   questions on the issue. Never ask what the
   issue, its comments or an earlier answer already answer. The harness writes the comment, the
   numbers, the example answer, the hidden count (a `harness-questions v1` line with `step=spec`) and
   the label `ai:needs-human`; never write them yourself.
   - The owner may have forgotten everything. Each question is understood with nothing else read:
     say a criterion, finding or earlier answer in words, and explain a term that is not in the
     glossary. Links and other detail go in `details`, which is shown last.
   - First the answers to an earlier round. An approver's comment that starts with `/run-next` holds
     answers on that line and below it, such as `1 yes, 3 b`. Strike out every question that is
     answered or no longer needed, and an optional enhancement the owner replied without choosing
     (it goes into out of scope as offered and not taken): `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-questions answered
     <issue> <number> <number>`. One that is unclear stays open.
   - Then ask: `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-questions ask <issue> --step spec
     <<'EOF'`, followed by a JSON list and `EOF`:
     `[{"question": "What is the largest export?", "recommended": "a", "why": "it fits one file",
     "problem": "An export has no upper limit.", "example": "A teacher exports a year of lessons.",
     "choices": [{"answer": "a", "get": "10 reports", "cost": "more exports"},
     {"answer": "b", "get": "20 reports", "cost": "a slow download"}]}]`. Every field but `why` is
     needed; `recommended` is one of the answers, which is what the owner types. Give only new
     questions: the ones still open are asked again with the numbers they had. A second round only
     when the answers open new gaps.
   - It says that it asked the owner? End the run. It says there is nothing to ask? Go on. Run it
     with an empty list `[]` when you have nothing new, so that the count is kept.
8. Write `specs/NNN-name.md` with the next free number, from `specs/_template.md` if the project has
   one, else `${CLAUDE_PLUGIN_ROOT}/templates/spec.md`: goal, out of scope, journeys, assumptions
   (possibly empty), ACs with a source each, citing the owner's answers. An enhancement becomes an
   AC only when the owner said yes; one declined or left unanswered goes into out of scope as
   offered and not taken. Where an answer changes an approved AC, the new spec names the AC it
   replaces; never edit the older spec. Fill in the plan-review line. Write each criterion so it
   can only be read one way:
   - One behaviour per criterion: who acts, what they do and what they observe.
   - A word such as fast, clear, easy or properly appears only with a number or the exact text
     that makes it testable.
   - A criterion that cannot be shown by a scenario says `Not testable by a scenario: <reason>`
     in its text, so the owner sees it before approving.
   - For each input, setting or access the feature depends on, criteria say that the problem is
     found before any change is made and before slow or costly work starts, that the message names
     what failed and what to do, and that several problems found together are reported together.
   - Use the glossary (the "Words used" table on `docs/product/README.md`) with its meanings. A
     new term the spec relies on is defined in the spec and added to the glossary in the same PR.
     A project with no glossary yet gets one, a "Words used" table, in that PR. A term you cannot
     define from the issue or the project's documents is a numbered question for step 7, with a
     recommended meaning. Found only now? Stop writing, ask it as step 7 says and end the run.
   - End the spec with the proof table under `## Proof`, one row per criterion: how a tester causes the
     case, and what is then seen, with the exact text of any message. A message to the owner says what
     failed and what the owner does next. For a criterion no scenario can show, the row says how a
     reader checks it. Cannot say how to cause the case or what is seen? The criterion is unclear:
     rewrite the criterion. A row that only repeats its criterion proves nothing.
9. Update or add the capability page in `docs/product/`. A criterion the new spec replaces moves to
   the page's History table with its old wording, its source and what replaced it. A spec that
   changes a page criterion, one onboarding wrote included, names it by its id, and the page keeps
   the old wording in its History table.
10. Run the spec check: `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-spec-check --spec
   specs/NNN-name.md`. Fix every line it reports and run it again; open the PR only when it passes.
11. A comment of the harness on the issue says `Its work is on the branch` and names one? An earlier
   run pushed its work there: check it out before step 8, go on from that branch, and open the PR
   from it. Do not start a second one. Otherwise branch `spec-NNN-name`. Commit, push, open a draft PR labelled `owner:ai` and `ai:spec-review`
   whose body has the line
   `Closes #<issue>`. The body also has a `## What the issue asks` section (each thing and the criterion or out of
   scope line that answers it), a `## Six angles` section (one line for each angle, with the
   criterion, question or "does not apply, because"), and a `## Cross-spec check` section: what was compared (each
   spec and product page, or "nothing to compare: the project has no specs yet"), then what was
   found: overlaps, contradictions, blind spots and enhancements, each with the owner's answer or
   "not answered". A kind with no finding says "Nothing found"; never leave one out. Say in the PR
   that it waits for an approver's spec approval; never write the approval command itself.
