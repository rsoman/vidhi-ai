# 049: The harness does the paperwork

- **Status:** approved (owner, PR #186); built (issue #185)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #185)
- **Technical plan:** `docs/plans/049-the-harness-does-the-paperwork.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #185 part 2; the owner's decisions of 2026-12-23. Replaces how spec 041 AC10 is
  done, for bugs and now for features.

## Goal

Reviewers spend their time on what a change does, because the harness itself does the parts that
follow a fixed rule.

## Out of scope

- Rewriting product pages. The product owner writes the rows with the spec; only the status word
  changes here.
- Checking explanations in languages other than Python.

## Journeys

1. The engineer pushes failing tests. The harness puts their output on the PR.
2. The engineer forgets to explain a small function. The harness names it at once, before a
   reviewer is paid to notice.
3. Review and QA pass. The harness marks the feature's rows on the product page as built, and the PR
   is ready.

## Assumptions

- A product page row names its spec and criteria in its Source column, as every row does today.
- One PR delivers a whole spec, as the pipeline builds it.
- In a project with other languages, the lead engineer still checks their explanations, as today.

## Acceptance criteria

- **AC1** Each time the engineer pushes new failing tests, the harness itself puts their failing
  output on the PR, in one comment that always shows the latest run. (issue #185 part 2; finding T8
  on PR 168)
- **AC2** Before a test review or a code review starts, the harness names every Python function,
  method and class with no explanation in the files the PR adds or changes, and the engineer's step
  is not finished until each has one. (issue #185 part 2; finding T9 on PR 168)
- **AC3** The check of AC2 says which changed code files it did not read because of their language.
  (edge case: a project with more than one language)
- **AC4** When review and QA leave no open finding on a feature, the harness changes the status of
  every planned row that names a criterion of the PR's spec to built. (issue #185 part 2; finding
  R2 on PR 168)
- **AC5** When review and QA leave no open finding on a bug fix, the harness changes the row the
  triage named from not yet working to built, and with nothing to change it makes no commit. (spec
  041 AC10)
- **AC6** The harness changes no other word of a product page, and uses no Claude run for the
  change. (safety; the page status run on #174 cost $0.20 and changed nothing)
- **AC7** When no product page names the PR's spec, or a row also names a spec that is not built
  yet, the harness changes nothing in that case and one comment names it and says what the owner
  can do. (edge case)
- **AC8** A commit that only changes these statuses starts no new review or QA. (spec 041)
- **AC9** A review raises no finding for a row that still says planned and that the harness will
  change. (finding R2 on PR 168)

## Decisions

- Owner, 2026-12-23: this work is done by code, not by Claude.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Push failing tests, then more after the test review | One comment, showing the second run |
| AC2 | Push a function inside a test with no explanation | "No explanation: `spoil` in tests/bdd/test_x.py, line 162. Add one line that says what it does." |
| AC3 | A PR that changes a Python and a TypeScript file | "Not checked: web/app.ts (only Python is checked)." |
| AC4 | A feature with three planned rows, review and QA clean | One commit that turns the three into built |
| AC5 | A bug whose row already says built | No commit and no team run |
| AC6 | Compare the page before and after | Only the status words differ |
| AC7 | A spec no page names | "No product page names spec 050. Ask the product owner to add its rows, or merge without them." |
| AC8 | The status commit of AC4 | The next message is that the PR is ready |
| AC9 | Review a feature whose rows say planned | No finding about them |
