---
name: plan
description: Write or revise the implementation plan for an approved spec, for the owner to read before any test is written. Usage /vidhi:plan <pr>.
disable-model-invocation: true
---

Spec 012 AC1 to AC6. `harness-step` has already checked the spec approval, and the design approval
on a screen change.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/engineer.md` and act as the engineer.
2. Read the approved spec, the code it touches, the rules you loaded and every comment on the PR.
   If the PR has a `Design approved` comment, the newest one names the screens to build.
3. Write or revise `docs/plans/NNN-name.md`, NNN being the spec's number, from
   `docs/plans/_template.md` if the project has one, else
   `${CLAUDE_PLUGIN_ROOT}/templates/plan.md`. A plan has two parts, under exactly these headings
   and in this order. The step fails when a heading is missing or has nothing under it.
   - "For the owner", a page of at most 400 words, headings included, that the owner can approve
     from with nothing else read. Its headings are `###`: "The problem" (with one example), "How it
     will work", "What you see, risk and pay", "Choices" and "Not tried". One with nothing to say
     reads "None" with the reason. The list of accepted and proposed risks goes at the end of this
     page and is not counted.
   - "Build sheet", then for whoever builds: "How it works" (with a Mermaid diagram),
     "Approaches", "The choice", "Design", "What could break it", "Reuse", "Walkthrough of one
     case", "Rules applied", "Parts", "Promises", "Changes" and "Tests". A builder who reads it has no design choice
     left to make.

   A spec that needs no plan review has the page for the owner, and in the build sheet only "The
   choice", "Reuse", "Promises", "Changes" and "Tests".
   - A costly choice is one that is expensive to change later, or that changes what the owner sees,
     risks or pays. Ask a costly choice as a numbered question before the plan is finished (step 5),
     then state the answer under "Choices". State every other choice there with its reason.
   - "Approaches": what speaks for and against each. Weigh the simplest way that removes the whole
     kind of problem. When there is only one sensible way, say so and why; make no other up.
     Each approach says four things: what you get, what it adds, what can go wrong, and when the
     recommendation would be wrong.
   - "Design": say whether each part has one job, whether any logic is repeated, and how it can be
     extended without rewriting it.
   - "What could break it": each future change that would make the design fail or need a rewrite,
     what would break, how likely it is, where it is known from, and whether it is handled or why
     the risk is accepted. Build nothing for a requirement that does not exist.
   - "Reuse": what already exists that the change reuses, and for each new thing that is like an
     existing one, why the existing one is not used.
   - "Walkthrough of one case": follow one real example and one failure from start to finish.
   - "Parts": for each part, class and interface the change adds or alters, its one job, what it
     must not do, what it passes on, and where differences, such as between operating systems, are
     handled.
   - "Rules applied": for each technology of the project, which of its rules shaped the design and
     how, or why none did. Name each old breach in the code you touch; it does not have to be
     fixed. For each technology that `harness-rules show` reports as "No rules for <name>.", write
     that sentence, word for word, under "Not tried" on the owner's page, in a small plan too.
   - Try what the plan relies on and nobody has proven, when that needs no password, costs nothing
     and changes nothing elsewhere. Say what you tried and what came out. Write trial code only in a
     temporary folder outside the repository, so no trial code reaches the PR.
   - What you did not try: ask it as a numbered question when being wrong about it would mean a
     costly choice, and otherwise list it under "Not tried" with what happens if it is wrong.

   Under `## Promises`, number each thing the plan says the build will do, change or answer
   (`1. ...`). Say what the spec leaves open and do not restate the
   spec. Then give the parts that change and why; new or changed types, functions and data; and the
   tests you will write for each AC. Under
   `## Tests`, give every AC and every promise a line (`- AC1: ...`, `- Promise 3: ...`, or
   `- AC1, Promise 3: ...`) with its test, or with the reason why no test is possible. The step
   fails when one is missing.
4. Write no tests and no code: change nothing outside `docs/plans/`, except the spec and product
   pages in the case step 8 describes. The step fails if you do. Trial code in a temporary folder
   outside the repository (step 3) is the one exception.
5. Something only the owner can answer, such as a new architecture decision (ADR)? The harness
   numbers the questions, posts them and labels the PR `ai:needs-human`; never write them in a
   comment yourself.
   - An approver's comment that starts with `/run-next` or `/revise-plan` holds answers on that line
     and below it, such as `1 yes, 3 b`. Strike out each question that is answered: `uvx --from
     "${CLAUDE_PLUGIN_ROOT}" harness-questions answered <pr> <number> <number>`.
   - Ask with `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-questions ask <pr> --step plan <<'EOF'`,
     followed by a JSON list and `EOF`: `[{"question": "...?", "recommended": "a", "why": "...",
     "problem": "...", "example": "...", "choices": [{"answer": "a", "get": "...", "cost": "..."},
     {"answer": "b", "get": "...", "cost": "..."}]}]`. Every field but `why` is needed, and
     `recommended` is one of the answers, which is what the owner types. Each question is
     understood with nothing else read. The ones still open are asked again with
     the numbers they had, also when your list is empty. Then stop.
   - A choice between two or more designs is never written into the question text. It has no
     `choices`; add `"options"`,
     each `{"name": "...", "get": "...", "adds": "...", "risk": "...", "wrong": "..."}` (what the
     owner gets, what it adds, what can go wrong, when the recommendation would be wrong); they are
     lettered a, b, c in order, and `recommended` is the letter. The harness keeps a choice back until the lead engineer has judged
     each option, so end the run after asking. A plain question has `choices` and no options.
   **A plan revised after the tests** has `## Tests to redo` in the build sheet: one line for each
   test file, `- path: change`, `- path: add` or `- path: remove` (remove also when only some of
   its tests go), or "None.". Rewrite it for each revision, and keep every file
   of an earlier one whose tests are not reviewed again yet: dropping one is refused. When the
   answer changes what the spec promises, change the spec too (step 8).
6. The owner's comments since your last plan are questions or changes, the lines under a
   `/revise-plan` command included. Answer each one in a
   reply, revise the plan where the answer changes it, and say what changed. Round after round,
   as often as the owner asks.
7. The lead engineer's findings on the plan (`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger
   show <pr>`, step `plan-challenge`): answer every one that is `open`, `accepted` or `upheld`,
   blocking or not. None can be deferred.
   - It is right: revise the plan, then `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger
     move <pr> <id> accepted --reply "..."`. Look for the same mistake in the other promises too.
     An `accepted` or `upheld` one is back because the last revision did not solve it: only revise.
   - It is wrong: `... move <pr> <id> disputed --reply "..."` with evidence from the spec, the code,
     a test or an ADR. The owner then rules on it.
   - It is real but not worth handling: offer it as a risk, `... harness-ledger move <pr> <id>
     proposed --harm "..."`, with one line of at most 150 characters that says what goes wrong for
     whom. A security finding cannot be a risk. The owner decides, never you.
   - The plan lists every proposed and accepted risk under `## Accepted risks`, at the end of the
     owner's page, one line each:
     `- P1: <the harm line, word for word>`. The step fails when one is missing or worded
     differently.
   The lead engineer closes them in the next challenge; you do not.

   **A part that keeps going wrong.** A finding with `part_call` says which part of the plan it is
   in. While the owner has a question on a part (`chosen` is empty or `others`), leave that part of
   the plan as it is and do not move its findings; answer the others. After the owner chose:
   - `redesign`: replace the design of that part, and under `## Redesigned parts` write one line for
     the finding that carries the choice, `- P2: <what the new design replaces>`. Then answer the
     findings as above.
   - `drop`: take the part out of the plan, and out of the spec, its proof table and its product
     page, which only this run may change. Then answer the findings as above.
   - `accept`: the finding is already an accepted risk; list it under `## Accepted risks`.
   - When the choice cannot be carried out (dropping the part would leave nothing to build), change
     neither plan nor spec and run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger hold <pr>
     <id> --reply "<what you need from the owner>"`.
8. **A change that reaches the spec.** When an approver asked for a change (`/revise-plan`) or
   answered a question of yours, a question about a part included (whatever was chosen), post a comment with the heading
   `### Criteria affected` and under it the criteria the change affects, such as `AC3, AC5`, or
   `none`. Change every criterion you name, with its proof row and a product page in
   `docs/product/`; only such a run may write them. A criterion you change and do not name, or name
   and do not change, fails the step. When the spec cannot be changed as needed (its scope would
   have to change), change neither plan nor spec and write `not possible: ` with what you need from
   the owner; the harness then waits for them. Never change whether the spec needs a plan review. A changed criterion asks for the spec approval and then the plan approval again.
9. Self-check, when you changed the plan for a finding, before you push. A rejected finding or one
   offered as a risk needs none. Post one comment:

   ## Self-check

   ### What else uses this

   Each other part of the plan that uses what you changed, and what you did to make sure it still
   holds. Nothing uses it? Say how you looked.

   ### P1

   One heading per finding you changed the plan for, with its id: the other forms of its example that
   you tried on the revised plan, and what happened with each.

   A form that still fails is fixed in the plan now, before the push. The step is not finished
   without this comment. When the harness says the self-check leaves something out, post the whole
   comment again, with every heading, even if the plan needs no further change.
10. Commit `Plan: <spec>`, push, and comment a short summary with a link to the plan. Say that the
   owner can ask questions. When the spec needs a plan review, say that the lead engineer reads the
   plan next and that the harness asks for the approval after that; do not ask for it yourself. Never write the approval command itself.

**A correction worth keeping.** When the owner says how something should have been designed, in a
way that also holds for later work, suggest it as a rule: give the rule in one line of at most 300
characters on standard input to `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github suggest-rule
<pr> --technology <a technology of the project, or all>`. The harness writes the `/add-rule` line
for the owner to post. Do not write that line yourself, and do not change a rule file for it. A
change that matters only to this ticket is not suggested. An `/add-rule` comment already posted is
a command for the harness: it needs no answer.
