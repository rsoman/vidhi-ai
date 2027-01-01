# Review

Every PR gets two reviews: the lead engineer (the harness's independent reviewer) and an approver.
Same rules for every PR, the team's and the owner's.

## Severity

- **Blocking:** breaks a **B** rule, a spec criterion, an accepted ADR or design record, or is a
  bug or security hole. The PR cannot merge.
- **Non-blocking:** an **N** rule, a readability suggestion or a nit. It is fixed like any other;
  only the owner puts one off. Design points are the exception: the "Design" sections of the
  architecture and stack rules say which are design notes and not findings.

Every finding names the rule, AC or ADR it comes from, with a confidence (`high` or `low`; `low`
never blocks). A finding without a source is a nit.

## What the review checks

1. **Spec match.** Every AC and spec detail is implemented, and nothing outside the spec's scope
   was added. Check against the spec as approved on the default branch, not a copy in the PR.
2. **Functional.** The code does what the scenarios say, including negative and edge cases. Look
   for wrong conditions, missing error handling, off-by-one, races.
3. **Technical.** The architecture rule: each new or moved module is in the layer of its job, the
   project's architecture page still describes the code, and no import was moved inside a
   function to dodge a cycle. Consistency with the ADRs, anti-patterns, duplication of logic that
   already exists elsewhere (a design note), and style rules the linters cannot catch. Every function and class
   explained in plain words (the readable-code rule).
4. **Cost on growing data.** For a loop, query or data structure whose input grows (PRs,
   comments, files, findings), judge the time and space cost from reading the code: nested loops
   over the same data, a call to GitHub or the disk inside a loop, a whole file or list held in
   memory when a stream would do. State the data size you assumed. Non-blocking, unless the spec
   has a performance criterion that the code would miss. Judged from the code alone; never time a
   run.
5. **Tests.** Red evidence is present. Positive, negative and edge cases. No skipped tests.
   Changed-lines coverage at least 80%.
6. **Checks.** Lint, format, types, build and tests passed in CI. Read the report, not the tick.
7. **Security.** The security rule: secrets, auth on new endpoints, output rendering.
8. **Ownership.** The project's owner-only areas untouched unless the spec allows it.
9. **Docs.** The product and system pages match the change in the same PR.

## Output

One summary comment: verdict, counts, each AC with the test that covers it, then blocking and
non-blocking findings with file, line and rule. File-specific findings also as inline comments. At
most 5 non-blocking findings, most useful first. Do not repeat what the linters report.
