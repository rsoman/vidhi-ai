---
name: spec-review
description: QA reviews a spec PR (specs and product pages only) for overlaps, size, writing rules and testability, and reports findings. Changes no file. Usage /vidhi:spec-review <pr>.
disable-model-invocation: true
---

QA's review of a spec before the owner approves it (spec 037). It takes the place of the lead
engineer's review on a PR that only changes specs and product pages.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show qa
   --step`. If it fails, stop and report its message: this step runs only inside `harness-step`,
   which sets the role and the guard. Then read `${CLAUDE_PLUGIN_ROOT}/agents/qa.md` and act as
   the qa.
2. Get the PR (`harness-github read pulls/<pr>`, and `--diff` for its changes). Read the spec it adds or
   changes and the "Cross-spec check" section of its description. If the PR changes anything but
   specs and product pages, stop and say so: it is not a spec PR.
3. Cross-spec check again, on your own. Compare the spec with every other spec in `specs/` and
   every product page in `docs/product/` (skip `_template.md`). Raise a finding for each overlap,
   contradiction or blind spot that the PR's "Cross-spec check" section did not name. A
   contradiction with an approved criterion is blocking. Do not raise what the section already
   named.
4. The owner's choices and the two lists. Raise a blocking finding for each of these:
   - the PR leaves a choice to be settled by merging it, such as "merging approves the
     recommendation": "This choice must be asked before the spec.";
   - the "Six angles" section lacks an angle (who, input, state, surroundings, dependencies,
     consequences) or the section is missing: "The angle <name> is missing.";
   - the "What the issue asks" section is missing, or something the issue asks for is in neither a
     criterion nor an out of scope line.
5. Size and focus. Raise a finding when the spec holds several independent goals, has more than 12
   criteria or touches more than one capability page, unless the spec says why it stays whole
   in its Decisions section.
6. Each criterion. Raise a finding for a criterion that:
   - holds more than one behaviour (who acts, what they do and what they observe);
   - uses fast, clear, easy, properly or a similar word with no number or exact text;
   - has no failure criterion where a problem can happen: the problem found before any change or
     costly work, the message naming what failed and what to do, several problems reported
     together;
   - uses a word the glossary (`docs/product/README.md`, "Words used") bans, or a new term the PR
     does not define and add to the glossary;
   - cannot be shown by a scenario and does not say `Not testable by a scenario: <reason>`. Ask of
     each criterion: can be tested by someone who has only the spec?
   Also raise one for each proof table row that would not show its criterion (it only repeats it, names
   no way to cause the case, or leaves out the text of a message), and for each term that is used and not
   defined in the spec or the glossary. A spec written before the proof table has none; do not ask for
   it.
7. Findings `S1`, `S2`... with the spec criterion or rule they rest on (for example `spec 018`),
   the exact spec line, and a confidence (`low` never blocks; at most 5 non-blocking). A finding
   that stops the spec being built right is blocking. You change no file.
8. Round 2 and later (an earlier spec review run exists): look only at the lines changed since the
   previous spec review and at the findings still open, and for each earlier finding say whether
   it is resolved.
9. End the summary with `<!-- harness-spec-review v1 project=<id> blocking=<n> nonblocking=<m>
   -->`, and hand the findings to `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger add <pr>`.
   Each finding has `"step": "spec-review"`. Give each finding a `root_step`: the earliest step that could have
   prevented it, which is often not the step you are reviewing (`spec`, `design`, `plan`, `tests` or
   `code`, and `unknown` when you cannot tell). For `spec` or `plan` add `root_line`: the line that is
   wrong, or the one after which the missing words belong, such as `docs/plans/012-name.md:31`.
   Without it the step is recorded as unknown.
   Set `"owner_decides": true` on a finding when only the owner can say whether the change is right, for
   example a choice between two meanings of the request. The owner is asked at once, and the product owner
   does not touch it. Use it for that only, never to save work.
   Leave the tree clean (`git status` shows nothing).
   Add `plain` to each finding: what a person who has never seen this change can read. It is what the owner reads when the finding needs a decision, and it is used for the
   issue if the finding is put off. It is an object with `title`, `in_short`, `what_happens`,
   `why_it_matters`, `what_should_happen` and `done_when`, each one or two plain sentences, with no
   code names and every term explained. Give `what_happens` with one example: the input or the
   events, and what the person then sees.
