---
name: bug-check
description: Check that a bug's reproduction test fails for the reported reason, which sets the freeze point. Usage /vidhi:bug-check <pr>.
disable-model-invocation: true
---

Spec 002 AC26.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   lead-engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/lead-engineer.md` and act as the lead-engineer.
2. Read the bug issue, the triage comment and the reproduction test. Run the test.
   When the bug is tied to a page criterion, judge the test against that criterion's wording.
3. It must fail, and for the reason the issue reports (the failing assertion matches the actual
   behaviour). Post a short comment with the failing output and your verdict.
   After step 4, so that it counts the findings you raised, and ending with
   `<!-- harness-bug-check v1 project=<id> blocking=<n> nonblocking=<m> -->` (`<id>` from
   `.harness/project.toml`). The harness counts the check as done only with this line.
4. If it passes, or fails for another reason, raise a blocking finding `T1` with `uvx --from
   "${CLAUDE_PLUGIN_ROOT}" harness-ledger add <pr>` saying why. Give each finding a `root_step`: the earliest step that could have
   prevented it, which is often not the step you are reviewing (`spec`, `design`, `plan`, `tests` or
   `code`, and `unknown` when you cannot tell). For `spec` or `plan` add `root_line`: the line that is
   wrong, or the one after which the missing words belong, such as `docs/plans/012-name.md:31`.
   Without it the step is recorded as unknown.
   Add `plain` to each finding: what a person who has never seen this change can read. It is what the owner reads when the finding needs a decision, and it is used for the
   issue if the finding is put off. It is an object with `title`, `in_short`, `what_happens`,
   `why_it_matters`, `what_should_happen` and `done_when`, each one or two plain sentences, with no
   code names and every term explained. Give `what_happens` with one example: the input or the
   events, and what the person then sees.

Before you finish, say for each finding that was not closed when you started whether it is fixed
now, also when the owner fixed it by hand: `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger check
<pr> <id> fixed` or `... check <pr> <id> not-fixed`. A bug is `fixed` only with `--fix <sha> --test
<path>` (for one the owner fixed by hand, their commit and a test added since); without them say `not-fixed`. Leave out findings about the plan and those that ask the
owner. The step is not finished without this.
