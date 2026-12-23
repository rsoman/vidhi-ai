# Plan 049: The harness does the paperwork, technical design

Technical plan for `specs/049-the-harness-does-the-paperwork.md`.

## How this can fail

**How it can fail**

- A row is marked built although its spec is only partly built. The rule trusts review and QA: they
  sign off every criterion, so a clean result is what "built" means here.
- The explanation check reads whole files. In an older project, a one-line change in a file with
  many unexplained functions makes the engineer explain all of them. The spec says it this way. It
  costs one larger PR per file, and it happens once per file.
- An explanation is there but says nothing useful. The harness cannot see that. The lead engineer's
  review still can.
- The branch moves while the harness writes its commit. The commit is then refused, never forced,
  and the step says so.

**Simpler ways**

- Let the harness edit and push with git, as the team does. That needs a sign-in for git in one more
  place. GitHub's own file calls work with the token the harness already has.
- Mark the rows built when the PR is merged. The pages would be wrong in the PR the owner reads, and
  the harness would have to write to the default branch, which it never does.
- Find the bug's row by reading the triage comment. The row's status already names the bug issue,
  and that does not depend on how Claude words a comment.

## Promises

1. One comment per PR holds the failing output of the new tests. It is written again after the tests
   step, after a triage that pushed changed tests, and before a bug check, so that it shows a bug's
   first test too.
2. The output is cut to what a comment can hold, says so when it is cut, and never shows a secret.
3. The explanation check reads every Python file the PR adds or changes, tests included. It runs
   after each step in which the engineer pushes, and before each test review, bug check and code
   review.
4. With an explanation missing, the engineer's step is not finished, and a review does not start. One
   comment names every place at once, and is updated, never repeated.
5. Code files in other languages, and a Python file that cannot be read, are named as not checked and
   stop nothing.
6. The page status step runs once review and QA are clean, for a feature or a bug fix. Only the
   harness runs it, with no Claude run.
7. On a feature it changes the rows whose status is exactly planned and whose source names a criterion
   of a spec in the PR. On a bug fix it changes the rows that are not yet working because of the
   PR's bug issue.
8. All changed rows are one commit on the PR's branch, and only the status words differ, line
   endings included.
9. A row that also names another spec changes only when a built row shows that the other spec is
   built. If no row tells, the row stays planned and the comment names it.
10. After that commit, neither review nor QA runs again. A later code change still brings them back.

## Changes

- `core/red_output.py` (new) and `services/red_check.py`: keep the failing output the red check already
  has, and make the comment.
- `core/explanations.py` (new): finds functions, methods and classes with no docstring, with Python's
  own parser. `services/explanations.py` (new): which files, and the comment.
- `core/page_status.py` (new): which rows change, the changed page text, and the rows that stay with
  the reason. `services/page_status.py` (new): the step itself.
- `adapters/github_files.py` (new): lists and reads the pages of a branch and writes one commit,
  through the GitHub API.
- `services/run_step.py`: a step of the harness itself, with a run record that says no Claude ran.
  It is close to the 300-line limit, so the branch is one call to a module of its own.
- `core/pipeline.py`: page status for features too. `services/around_step.py`, `services/gates.py`:
  promises 1, 3 and 4.
- `skills/page-status` is removed. `skills/review`: no finding for a row the harness will change.
  `skills/tests`: no pasting of the red output. `skills/run`: the step order.
- `docs/system/`, the product rows of this spec, the setup guide, CHANGELOG. A model or turn limit
  set for `page-status` in a project's settings is ignored, not refused.
- No new dependency and no new architecture decision.

## Tests

- AC1, Promise 1, Promise 2: two runs leave one comment with the second output; a bug's first test; a
  very long output; an output with a secret and one with a code fence.
- AC2, Promise 3, Promise 4: a function inside a test, a method, a class, an async function; the exact
  message; two files named together; the step is not finished; the review does not start; a second
  run clears the comment.
- AC3, Promise 5: a TypeScript file, a Python file with a syntax error, a picture (not named).
- AC4, AC5, Promise 6, Promise 7: a feature with three planned rows on two pages; a bug row; a row
  already built; a row planned for another spec; no commit when nothing changes.
- AC6, Promise 8: the page before and after differs only in the status words, also with Windows line
  endings; Claude is never started; one commit.
- AC7, Promise 9: no page names the spec (exact message); a row that names two specs, with the other
  one built, planned and unknown.
- AC8, Promise 10: the pipeline's next step after the status commit, and after a later fix.
- AC9: the review skill says which rows raise no finding.

## Risks

- Writing a commit through the GitHub API is tested against a stand-in. The next pipeline run is the
  first real one. If the App may not write, the step fails with GitHub's answer and changes nothing.
- The status commit makes the PR's checks run once more.
- AC9 and the usefulness of an explanation depend on Claude following its instructions.

## Non-behavioural criteria

- [ ] Lint, format, types, import layers and tests pass in CI.
- [ ] At least 80% of changed lines covered.
