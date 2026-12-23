# Plan 047: Each criterion is proven before QA reads the spec, technical design

Technical plan for `specs/047-each-criterion-is-proven-before-qa-reads-it.md`.

## How this can fail

**How it can fail**

- The product owner fills the table with rows that repeat the criterion. The spec check cannot see
  that. Only QA can, and QA then finds the same unclear criterion as today.
- A longer spec is read less carefully. The table comes last, so the owner can stop before it.
- An early approval is judged at the wrong moment and either slips through or is refused for ever.
  So the harness decides once, right after QA's review ends, and writes the answer on the PR.

**Simpler ways**

- Refuse every approval that comes before QA has finished. Less code, but the owner would have to
  approve twice also when QA finds nothing. The spec chose otherwise.
- Tell the product owner to try each criterion in its head, with no table. Nothing would show that
  it was done, and the engineer would get no exact messages to write tests from.
- Put cause and result inside each criterion. The criteria would be harder for the owner to read.

## Promises

1. The spec check reads the table under `## Proof`: any row whose first cell names `ACn` belongs to
   that criterion. A `|` written as `\|` inside a cell does not split it.
2. The table is checked in a spec that is not on the default branch yet, and in one that already has
   a table there. An older spec without one is never asked for it, by hand or in CI.
3. The three kinds of table problem come in the same list as the other problems, each with its line
   and how to fix it.
4. Right after a spec review finishes with a finding open, blocking or not, the harness answers each
   approval posted before that moment, once. An answered approval never counts again.
5. When the review leaves nothing open, the earlier approval counts and the pipeline goes on.
6. A review that does not finish answers no approval.
7. The gate for running by hand and the pipeline use the same function to decide whether the spec is
   approved.
8. The spec template has the Proof section, and the spec, QA, tests and test review instructions
   use it.

## Changes

- `core/proof_table.py` (new): reads the table and names its problems. `core/spec_check.py` is close
  to the 300-line limit, so this is a module of its own.
- `services/spec_check.py`: decides whether the spec needs a table (promise 2) and joins the lists.
  By hand it compares with `origin/HEAD`. When that is missing, it checks the table.
- `core/spec_approval.py` (new): whether an approver's approval counts, and which ones the review
  overtook.
- `services/around_step.py`: after a finished spec review, posts the replies.
- `services/gates.py`, `services/pipeline_plan.py`: use `core/spec_approval.py`.
- `templates/spec.md`, `specs/_template.md`, `skills/spec`, `skills/spec-review`, `skills/spec-answer`
  (a changed criterion changes its row), `skills/tests`, `skills/review-tests`, `agents/`.
- `docs/system/`, the product rows of this spec, the setup guide where it describes a spec,
  CHANGELOG.
- No new dependency and no new architecture decision.

## Tests

- AC1, AC6, Promise 8: the templates have the section, and the spec skill asks for a row per
  criterion, also for one that only a reader can check.
- AC2, AC3: the spec skill asks for the exact message with the next step, and for a numbered question
  with a recommended answer when a term cannot be defined. What the product owner then writes cannot
  be tested by code.
- AC4, Promise 1, Promise 3: a missing row, an empty cell, a row for a criterion that does not exist,
  a `\|` in a cell, and all of them together with a missing section.
- AC5, Promise 2: on a real git repository: a new spec without a table fails; an older one that a PR
  edits passes; one that had a table on the default branch and loses a row fails.
- AC7, AC8: the spec review and test review skills name both kinds of finding.
- AC9, Promise 4, Promise 5, Promise 6: an approval during a review that finds `Q1` gets the exact
  reply once and does not count after `Q1` is closed; a new approval does; a clean review lets the
  early one count and the plan starts; an unfinished review posts no reply.
- Promise 7: the same comments give the same answer in the gate and in the pipeline.

## Risks

- Run by hand, a spec that QA never reviewed can still be approved, as today. The pipeline always runs
  the review.
- Specs 046 to 049 already have tables. If the new check finds a problem in one of them, I fix the
  table and say so in the PR.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
