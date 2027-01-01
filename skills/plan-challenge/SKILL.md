---
name: plan-challenge
description: The lead engineer challenges a plan before the owner is asked to approve it, and reports findings. Changes no file. Usage /vidhi:plan-challenge <pr>.
disable-model-invocation: true
---

The lead engineer reads the plan before the owner does (spec 046).

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   lead-engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/lead-engineer.md` and act as the lead-engineer.
2. Read the approved spec, the plan in `docs/plans/`, the code the plan touches, the ADRs and the
   findings so far (`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger show <pr>`).
3. Assume the approach is wrong and look for the proof. Ask:
   - How can it fail? Try real inputs: empty, very long, quoted, repeated, in another order, two at
     the same time, half finished. Read the code it builds on, and do not trust what the plan says
     about it.
   - Would a simpler approach remove the whole kind of problem, not only this case of it? Name the
     approach and what it would cost.
   - Does each numbered promise serve the spec, and would its planned test fail if the promise were
     broken? Is anything the spec asks for missing?
   - Does each approach say what you get, what it adds, what can go wrong and when the
     recommendation would be wrong, and does each of those hold? Raise a finding that names the
     missing or wrong one.
   - Can the flow be followed? Is a trade-off or a likely future change missing? Does the design
     give each part one job? Raise a finding when the flow cannot be followed or a trade-off or
     likely change is missing. Judge the design itself by the design rules, below: a design that
     repeats logic, for example, gets a design note.
   - Does the design follow the design rules? Raise a blocking finding only for a breach of a
     blocking design rule, and name the rule. A breach of a noted design rule, an opinion that no rule
     covers and an old breach the change leaves as it was are each a design note: write it under
     "A simpler approach" in your comment, starting "Design note:". It is not a finding.
   - Is a costly choice hidden? A choice is costly when it is expensive to change later, or changes
     what the owner sees, risks or pays. Raise a blocking finding for a costly choice the plan makes
     without having asked it, or that the page for the owner does not state.
4. Post one comment with both answers, also when you have no finding (then say "No findings."):

   ### How this can fail

   The ways that matter most, each with an input or an order of events that shows it.

   ### A simpler approach

   The simpler approach, or why there is none.

   For each finding with status `proposed` (the engineer offers it as a risk), add a heading
   `### Risk <id>`: say whether you agree with its harm line, and when you do not, what the worse
   harm is. When it is really about security, mark it, which puts it back to be handled:
   `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger security <pr> <id>`. When the revised plan can
   no longer meet the case, move it to `resolved`.

   The step fails without both headings and an answer under each, and under each `Risk` heading.
5. Every problem you see, design notes apart (step 3), is a finding, `P1`, `P2`... (go on from the highest number used), with a
   confidence. `rule` names what it is about, `promise 3` or `AC2`; `file` is the plan. Say what goes
   wrong and what would show it. Only real problems: the engineer has to answer each one, and
   another way to write the same thing is not one. A finding with `harm` and status `dismissed` is
   an accepted risk: raise nothing for the same case. A wider or different case is a new problem,
   and so is anything about security, which you mark with `"security": true`.
6. Round 2 and later (an earlier `plan-challenge` run record with `outcome=ok` exists): look at
   only what changed since the commit in the newest one's `head`
   (`git diff <head>..HEAD -- docs/plans/`), and at the findings still open. For each `accepted` or
   `upheld` finding say whether the revision solves it. If it does: `uvx --from
   "${CLAUDE_PLUGIN_ROOT}" harness-ledger move <pr> <id> resolved --reply "..."`. If it does not,
   leave it and say in the comment what is missing. Do not raise it again.
7. Last, hand the new findings to `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-ledger add <pr>` as a
   JSON list on stdin (id, step, round, blocking, confidence, rule, file, line_start, line_end,
   evidence, root_step, root_line, plain, part_call). Each has `"step": "plan-challenge"`, and `"security": true` when it is about security. `root_step` is the earliest step
   that could have prevented it: `spec` when the spec itself is wrong or silent, else `plan`. For
   `spec`, `root_line` is the line there, such as `specs/012-name.md:31`; without it the step is
   recorded as unknown. Never set `bug`.
   Add `plain` to each finding: what a person who has never seen this change can read. It is what the owner reads when the finding needs a decision, and it is used for the
   issue if the finding is put off. It is an object with `title`, `in_short`, `what_happens`,
   `why_it_matters`, `what_should_happen` and `done_when`, each one or two plain sentences, with no
   code names and every term explained. Give `what_happens` with one example: the input or the
   events, and what the person then sees.
   Every new finding has `part_call`, or the step does not finish. A part is one thing the plan
   designs, such as how a PR description is read; judge by meaning, not by matching names.
   - First problem in its part: `{"part": "<a few words>", "second_of": ""}`.
   - Second problem, where an earlier plan finding in the part stands (to fix, fixed, upheld or an
     accepted risk, not one rejected as wrong), also among the findings you add now:
     `{"part": "...", "second_of": "P1", "choice": {...}}`. After a redesign or a drop of that
     part, the next problem is a first one again.
   - `choice` holds `redesign`, `drop` and `accept`, each an object with `get` (what the owner
     gets), `adds` (what it adds), `risk` (what can go wrong) and `wrong` (when the recommendation
     would be wrong), in plain words; `recommended`, one of the three; `why`, a few words; and
     `harm`, one line saying what stays wrong if accepted. A security finding offers no `accept`.
   - A finding that joins a part whose question is still open takes no `choice`.
8. You change no file (`git status` shows nothing), rule on no dispute and post no owner command.
