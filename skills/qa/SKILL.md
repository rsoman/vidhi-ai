---
name: qa
description: Run the suites and probes, sign off each AC with evidence, and report findings with repros. Changes no file. Usage /vidhi:qa <pr>.
disable-model-invocation: true
---

Spec 002 AC15, AC16.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show qa
   --step`. If it fails, stop and report its message: this step runs only inside `harness-step`,
   which sets the role and the guard. Then read `${CLAUDE_PLUGIN_ROOT}/agents/qa.md` and act as the
   qa.
2. Check out the PR head. Round 2 or later (an earlier `harness-qa` marker exists): note the files
   changed since that run. If the PR has a `Design approved` comment, check the screens against
   the version it links (the newest comment).
3. Run every suite the project has, and its accessibility and screenshot checks where it has them.
4. Probe: about 10 per new endpoint or screen (round 2: only where code changed), as throwaway
   scripts in the system temp folder.
5. Post one report: sign-off table (every AC: pass or fail, evidence; for a bug PR tied to a page criterion, that criterion), findings `D1`, `D2`... with
   exact repro and confidence, ending with `<!-- harness-qa v1 project=<id> blocking=<n>
   nonblocking=<m> -->`.
6. Hand findings to `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger add <pr>`. Give each finding a `root_step`: the earliest step that could have
   prevented it, which is often not the step you are reviewing (`spec`, `design`, `plan`, `tests` or
   `code`, and `unknown` when you cannot tell). For `spec` or `plan` add `root_line`: the line that is
   wrong, or the one after which the missing words belong, such as `docs/plans/012-name.md:31`.
   Without it the step is recorded as unknown.
   Set `"owner_decides": true` on a finding when only the owner can say whether the change is right, for
   example behaviour that no criterion covers. The owner is asked at once, and the engineer does
   not touch it. Use it for that only, never to save work.
   Leave the tree
   clean (`git status` shows nothing).
   Add `plain` to each finding: what a person who has never seen this change can read. It is what the owner reads when the finding needs a decision, and it is used for the
   issue if the finding is put off. It is an object with `title`, `in_short`, `what_happens`,
   `why_it_matters`, `what_should_happen` and `done_when`, each one or two plain sentences, with no
   code names and every term explained. Give `what_happens` with one example: the input or the
   events, and what the person then sees.

Check scope: when the prompt ends with "Check scope: scoped", this is a check of a small fix. Start
your report with the line the prompt gives, and follow the reading it describes. When the fix reaches
beyond the findings it names, do a full check instead and start with the line the prompt gives for
that. "Check scope: full" gives the reason as the line to start with. A prompt with no check scope
is a full check as before.
In a scoped check, too: Run every automated test (step 3). Mark each criterion it does not sign off
again as "Carried over from <commit>", with the commit the prompt names, or the one its own earlier
row names. A criterion whose earlier sign-off did not pass is checked in full and named.

A finding with `harm` and status `dismissed` in `harness-ledger show <pr>` is an accepted risk:
the owner chose not to have that case handled. Raise nothing for the same case. A wider or different
case is still a finding, and so is anything about security.

Before you finish, say for each finding that was not closed when you started whether it is fixed
now, also when the owner fixed it by hand: `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger check
<pr> <id> fixed` or `... check <pr> <id> not-fixed`. A bug is `fixed` only with `--fix <sha> --test
<path>` (for one the owner fixed by hand, their commit and a test added since); without them say `not-fixed`. Leave out findings about the plan and those that ask the
owner. The step is not finished without this.
