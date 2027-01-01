---
name: review
description: Review a pull request against the spec, the ADRs and the rules, with blocking and non-blocking findings. Usage /vidhi:review <pr>.
disable-model-invocation: true
---

Spec 002 AC14, AC16.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   lead-engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/lead-engineer.md` and act as the lead-engineer.
2. Get the diff and the PR (`harness-github read pulls/<pr>`, and `--diff` for its changes). Find the spec
   the PR names; a code PR with no approved spec is a blocking finding, except a bug PR tied to a
   page criterion on the default branch: judge it against that criterion's wording and raise no
   finding for naming no spec.
3. Follow the review rule you loaded. The AC-to-scenario check was done in `vidhi:review-tests`;
   here check the code, the plan, the ADRs, the `docs/system/` and `docs/product/` pages for drift,
   and that the test guard passed.
   Compare the code with the approved plan (the newest `Plan approved` comment, or the PR's plan
   file when no approval was needed). A difference the PR does not explain is a finding that
   cites the plan. A plan changed during the build is a finding too, saying what changed, so the
   owner can decide whether it stands (spec 012 AC13, AC14).
   Raise no finding for a row that still says `planned` and names the PR's spec, or that says `not yet
   working` because of the PR's bug: the harness changes both to `built` after review and QA. Do not
   look for missing docstrings in Python code: the harness has checked that. Say so when one is
   misleading.
4. Finding ids `R1`, `R2`...; file-specific ones also as inline comments
   (`harness-github review-comment <pr> --path <file> --line <n>`). Each has a confidence
   (`low` never blocks). A design blocks only for a breach of a blocking design rule, which the
   finding names. A breach of a noted design rule, an opinion that no rule covers and an old breach that
   the change left as it was are each a design note: write it in the summary, starting "Design
   note:", not as a finding. At most 5 non-blocking. Breaking an accepted ADR is blocking; a clearly
   simpler design that no rule covers is a design note.
5. Round 2 and later: only the commits since the previous review, and for each earlier finding
   whether it is resolved.
6. End the summary with `<!-- harness-review v1 project=<id> blocking=<n> nonblocking=<m> -->`, and
   hand the findings to `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger add <pr>`.
   Set `"owner_decides": true` on a finding when only the owner can say whether the change is right, for
   example a change of an approved plan that works. The owner is asked at once, and the engineer does
   not touch it. Use it for that only, never to save work.
   Give each finding a `root_step`: the earliest step that could have
   prevented it, which is often not the step you are reviewing (`spec`, `design`, `plan`, `tests` or
   `code`, and `unknown` when you cannot tell). For `spec` or `plan` add `root_line`: the line that is
   wrong, or the one after which the missing words belong, such as `docs/plans/012-name.md:31`.
   Without it the step is recorded as unknown.
   Add `plain` to each finding: what a person who has never seen this change can read. It is what the owner reads when the finding needs a decision, and it is used for the
   issue if the finding is put off. It is an object with `title`, `in_short`, `what_happens`,
   `why_it_matters`, `what_should_happen` and `done_when`, each one or two plain sentences, with no
   code names and every term explained. Give `what_happens` with one example: the input or the
   events, and what the person then sees.

Check scope: when the prompt ends with "Check scope: scoped", this is a check of a small fix. Start
your summary with the line the prompt gives, and follow the reading it describes. When the fix reaches
beyond the findings it names, do a full check instead and start with the line the prompt gives for
that. "Check scope: full" gives the reason as the line to start with. A prompt with no check scope
is a full check as before.

A finding with `harm` and status `dismissed` in `harness-ledger show <pr>` is an accepted risk:
the owner chose not to have that case handled. Raise nothing for the same case. A wider or different
case is still a finding, and so is anything about security.

Before you finish, say for each finding that was not closed when you started whether it is fixed
now, also when the owner fixed it by hand: `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger check
<pr> <id> fixed` or `... check <pr> <id> not-fixed`. A bug is `fixed` only with `--fix <sha> --test
<path>` (for one the owner fixed by hand, their commit and a test added since); without them say `not-fixed`. Leave out findings about the plan and those that ask the
owner. The step is not finished without this.
