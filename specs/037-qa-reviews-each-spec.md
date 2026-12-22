# 037: QA reviews each spec before the owner approves it

- **Status:** approved (owner); not built yet (issue #97)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #97)
- **Technical plan:** `docs/plans/037-qa-reviews-each-spec.md` (written by the engineer after the
  ACs are approved)
- **Plan review:** needed
- **Source:** issue #97; the owner's answers of 2026-12-22 in the project thread.

## Goal

A spec reaches the owner after someone other than its writer has checked its content, so gaps and
clashes are found before anything is built.

## Words this spec adds

- **Spec PR:** a PR that adds or changes a spec and changes nothing but specs and product pages.

## Who it is for

- **The owner**, who approves specs.
- **QA** (team role), who reviews them, and **the product owner**, who answers the findings.

## Out of scope

- Who reviews the other steps.
- A PR that changes a spec together with code. It keeps today's review.
- Reducing what QA reads to save tokens.

## Journeys

1. **Review.** A spec PR is opened. QA reviews it and posts findings.
2. **Answer.** The product owner accepts a finding and changes the spec, or rejects it with
   evidence, and the owner rules as on any finding.
3. **Approve.** The owner approves once no blocking finding is open.

## Assumptions

- One QA run takes the place of the lead engineer's run on a spec PR, so the owner does not pay
  for two reviews.
- On a spec PR the owner wrote by hand, QA's findings are posted and the team changes nothing; the
  owner decides what to change before merging.

## Acceptance criteria

- **AC1** When a spec PR is opened, as a draft or ready, QA's spec review starts on its own, with
  the same off switch and refusals as the automatic review. (owner's answer 2026-12-22; changes
  spec 004 AC1 for spec PRs, which are opened as drafts)
- **AC2** On a spec PR the lead engineer's review does not run. (owner's answer 2026-12-22;
  narrows spec 004 AC2)
- **AC3** In the pipeline, QA's spec review runs after the spec step and before the pipeline asks
  for the spec approval. (spec 011 AC5)
- **AC4** QA compares the spec with every other spec and product page and raises each overlap,
  contradiction or blind spot that the PR's cross-spec check did not name. (issue #97)
- **AC5** QA raises a finding when the spec holds several independent goals, has more than 12
  criteria or touches more than one capability page, unless the spec says why it stays whole.
  (issue #97; spec 019 AC6 to AC8)
- **AC6** QA raises a finding for a criterion that breaks a writing rule of spec 018 or cannot be
  tested. (issue #97)
- **AC7** QA's findings have ids, sources, confidence and blocking rules like any review finding,
  and QA changes no file. (issue #97; spec 002 AC15, AC19)
- **AC8** The product owner answers each finding by changing the spec or by rejecting it with
  evidence, and a rejected finding goes to the owner to rule on. (spec 002 AC17, AC18)
- **AC9** While a blocking finding is open, a spec approval does not count, and the reply names the
  open findings. (owner's answer 2026-12-22)
- **AC10** After the spec changes, the next spec review looks only at what changed and at the
  findings still open. (spec 002 AC16)
- **AC11** A spec review that does not finish says so and records no findings. (spec 004 AC12)
- **AC12** The spec check warns, without failing, about more than 12 criteria and about the words
  fast, clear, easy or properly with no number in the same criterion. (issue #97; spec 017)

## Decisions

- Owner and Claude, 2026-12-17: QA, not the lead engineer, reviews specs.
- Owner, 2026-12-22: it runs on its own, replaces the lead engineer's review on spec PRs, and its
  blocking findings block until ruled on.
