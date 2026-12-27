# Plan 067: the status comment shows a ticket's totals

Technical plan for `specs/067-a-ticket-shows-its-totals.md` (issue #214).

## The problem

Each run posts its own time, turns and cost. To know what a ticket has taken, the owner opens the
issue and every PR and adds the run records up by hand. A ticket with a spec PR and a code PR can
easily hold 20 of them.

## How it works

Nothing new is stored. Each time the harness posts a run record, it reads all run records of that
ticket again, works out one line and writes it into the status comment of each place.

```mermaid
flowchart LR
  run[A run ends] --> post[Post its run record]
  post --> ticket[Find the ticket: lowest issue closed, and the PRs that count for it]
  ticket --> read[Read the run records of every place]
  read --> line[Add them up into one line]
  line --> write[Write the line into each place's status comment]
```

1. From the place of the record, take the lowest issue it closes (a PR), or the place itself (an
   issue, or a PR that closes nothing). A closing line shown only as an example, or naming a number
   that is not an issue or no longer exists, does not count.
2. The places of the ticket are that number and every PR whose lowest closed issue is that number.
3. Read the comments of every place. If any read fails, write nothing and log why.
4. Add up the records and write the line. A status comment is changed in place, or posted when
   there is none.
5. When the pipeline later changes the status text, the totals line is carried over.

## Approaches

| Approach | For | Against and how it fails |
|---|---|---|
| Recompute from the run records each time one is posted | One source of truth. Old tickets are right at their next run. A missed or clashing update heals itself | Some extra GitHub reads at the end of every run |
| Keep a running sum in the status comment and add each run to it | Fewer reads | Two runs at once lose one. A missed update stays wrong for ever. Earlier runs need a separate back-fill |
| A separate GitHub job that recomputes when a record appears | Nothing changes in the run itself | Misses nothing only if every project has the job. Runs on the owner's computer depend on GitHub. One more workflow to keep |
| Let the GitHub client notice a run record and update the totals by itself | No caller can forget | Hidden behaviour in an adapter, which would then hold the ticket rules (breaks the layers) |

**How to tell a real closing line from an example**

| Approach | For | Against and how it fails |
|---|---|---|
| More hand-written rules for fences, comments and indentation (also the lead engineer's fix for P9: read fences and comments in one pass) | No new library | Each round has found another Markdown case the rules get wrong (P3, P6, P8, P9) |
| A Markdown parser (`markdown-it-py`) says which lines are code or a comment | Removes that kind of fault: fences, indentation, lists and comments are read by the CommonMark standard, which GitHub builds on | One more dependency for the harness. The two inline rules below stay ours |
| Ask GitHub which issues a PR closes | No reading of our own | It follows GitHub's rule, not the harness's: a "fixes #12" inside a sentence would count, and it covers only PRs into the default branch (from GitHub's documentation, not checked here). A new kind of GitHub call |

## The choice

Recompute each time, started by one function, `post_run_record`, that every record writer calls.
It removes drift and back-fill as kinds of problem. A test keeps every record writer on that
function. The price is a few more reads per run: one page of the PR list per 100 PRs, and two or
three reads for each place of the ticket.

For closing lines, the Markdown parser: it ends the run of one-off rules. The pattern that finds a
closing line stays the one the pipeline uses today.

## Design

| Part | One job |
|---|---|
| `core/ticket_totals.py` (new) | Turn a list of run records into the totals line. Pure |
| `core/status_comment.py` | Words of the status comment, now also putting in and reading out the totals line, and saying whether a comment is the status comment |
| `core/interview.py` | The one rule for what is not part of the conversation, now including the status comment |
| `adapters/github_files.py` | Read the closing lines of a PR description, asking the Markdown parser which lines are examples |
| `services/ticket_totals.py` (new) | Find the ticket's places, read the records, ask for the line, have it written. Holds `post_run_record`, which also picks who writes |
| `services/status_comment.py` | The only writer of the status comment: for the status text and for the totals line |
| `config/wiring.py` | Make a client that writes as the agent App, for when a person's login posted the record |

No logic is repeated: the words for time, turns and cost come from the existing `run_figures`,
records are read with `read_run_records`, and both writes of the status comment find it the same
way. A new figure is one more sum in the core module. A new kind of record writer calls
`post_run_record` and needs nothing else.

**One identity rule.** The status comment must be the agent App's, or the pipeline would not know
it as its own and would post a second one. `post_run_record` looks at who wrote the record it just
posted:

- An account whose status comments count (trusted, not an approver), as in every GitHub job: the
  same client writes the totals. No job needs a second variable.
- Anyone else, as for a step on the owner's computer: an agent App client is made from the agent
  token or key, and the App's login is added to the trusted accounts for the reading. With neither,
  nothing is written and the log says why.

The automatic review is the one case where the posting client may not write on the issue. Its
totals are written by a job of their own, on a fresh runner with only the default branch checked
out, so the stronger token never meets the PR's files or anything Claude ran. This is the owner's
answer 1a, as a separate job rather than a step inside the review job.

## What could break it

| Change or event | What happens | Likelihood, source | Handled or accepted |
|---|---|---|---|
| Two runs of one ticket end at the same moment | The line can miss one run until the next run ends. Where no status comment existed, two could be posted | Low: an automatic review beside a pipeline step (two concurrency groups, `review.yml` and `step.yml`) | Accepted. A lock across workflows costs more than the fault |
| A GitHub token without the needed right | The line is not written there; the log says so | Until the owner applies the workflow files (inferred from GitHub's permission model, not run) | Handled by the workflow changes (owner's answer 1a) |
| A PR description closes an issue only inside an example, or names a number that is no issue or was deleted | It does not count for the ticket. The pipeline still reads the first closing line its own way | Low (plan findings P3, P7) | Handled for the totals. The pipeline's own reading is left as it is: changing it is not this spec |
| A closing line shown as an example in a way other than code or a comment, such as a `<pre>` tag | It counts | Very low (inferred) | Accepted |
| A closing line shown as an example inside backticks that open and close on different lines | It counts | Very low (plan finding P8) | Accepted. Pairing across lines would let one stray backtick hide a real closing line |
| GitHub shows a description differently from the CommonMark standard, or a new parser version reads it differently | A PR could count for the wrong ticket until its description is edited | Very low (inferred: GitHub's Markdown extends CommonMark) | Handled by tests of each case and the locked version in the repository |
| An approver pastes a whole run record as a comment of its own | It is counted | Very low. A run on the owner's computer posts under that login, so the two look the same; the weekly file reads them the same way | Accepted |
| A new record writer that posts without `post_run_record` | Its runs are counted only at the next run | Medium | A test fails on it |
| Very many PRs in a repository | More pages read at the end of each run | 3 pages at about 286 PRs | Accepted |
| A new kind of run that uses no Claude | It is recognised by `harness=none` with no "usage unknown"; a writer that sets this wrongly hides a gap | Low | Covered by tests of today's two writers |
| Tests that take "the last comment" to be the run record | They fail, because a status comment may now follow it | Certain, for example `tests/test_page_status_by_code.py`, `tests/test_interview.py`, `tests/test_onboarding_on_github.py`, `tests/bdd/test_run_figures_feature.py`; the minimal fake in `tests/test_run_ran_by.py` also needs the new reads | The tests step changes how they find the record, not what they check, with the owner's permission where the guard asks for it |

## Promises

1. Every run record the harness posts is followed by a totals update for its ticket. All five
   writers (team step, product page step, plugin failure, terminal interview, failed interview job)
   go through `post_run_record`.
2. A ticket's root is the lowest issue number a PR closes, else the place itself. A PR is a place
   of the ticket only when its lowest closed issue is the root. All closing lines of a PR are read,
   only from PRs, never from an issue's text. A Markdown parser reads the description first, and
   these do not count: code blocks (fenced or indented) and comments that start a line, both as
   the CommonMark standard defines them, then, within one paragraph, text between backticks on one
   line and closed comments. So a fence or comment mark inside the other, or inside a sentence,
   starts nothing. A list item counts however deep it is. A fence or a line-starting comment that
   is never closed runs to the end of the description, as GitHub shows it; an unclosed comment
   mark inside a sentence hides nothing. A backtick never pairs with one on another line. A number
   that GitHub answers "not found" (404) or "gone" (410) for, or that is a PR, is skipped and the
   next lowest is taken; any other failed read is promise 9. The pipeline keeps using the first
   closing line for its own work, as today.
3. Only whole run record comments from trusted accounts count. The agent App's login is trusted
   also on the owner's computer when `VIDHI_AGENT_SLUG` is not set.
4. A record used no Claude when it says `harness=none` and not `usage=unknown`. Its zeros add
   nothing and are never a gap.
5. Time is not known when the record has none, or says `usage=unknown` with 0 seconds. Turns are
   not known when the record has none. Cost is not known when the record has none and no
   `usage_on`. A recorded 0 is a known figure.
6. Costs are added as decimals from the four places the records hold, and rounded once, by the
   same code that writes a run record's figures.
7. The status comment holds the line under the status text, followed by a hidden
   `harness-totals` marker. A later change of the status text keeps it.
8. The status comment is written as the agent App: with the posting client when the record shows
   that it is the App, else with a client made from the agent token or key. With neither, nothing
   is written and the totals message gives that as the reason. A failed interview on GitHub is
   counted with the variables its job has today.
9. A failed read, or a failed App token, leaves every line as it was, logs the spec's AC12 message
   and changes neither the step's exit code nor its result. A refused write is logged as today
   ("The status comment could not be written") and the other places are still written.
10. A status comment is never taken as something the team said in an issue interview, neither when
    looking for the shown draft nor when checking that a run said something.
11. A run that leaves no run record (cut off before Claude's final message) is not counted and
    starts no update. The one exception is the job of promise 13, which writes the line again from
    the records there are; on a ticket older than this feature that adds the line.
12. The system pages name the two new modules and the flow.
13. After an automatic review, also a failed or cancelled one, a separate job that runs no Claude
    updates the totals. It uses only the default branch's files and always adds up again, without
    looking for the review's own record, so a record with no link to the run is counted too.
14. The interview, onboarding and architecture review jobs may read PRs, and a new ADR (0013)
    amends ADR 0005 for the second token.

## Tests

Scenarios in one feature file tagged `@spec-067`, run against the in-memory GitHub; the core
rules also as plain tests.

- AC1, Promise 6: 8 records give the spec's example line; one record gives `1 run`, and no line per
  step.
- AC2, Promise 3: a terminal interview, a failed, a stopped and a repeated run and a run on a PR
  closed unmerged give 5 runs; a quoted record and an outside account's copy add nothing; a local
  run counts records of the App with no slug set.
- AC3: the same line on the issue, the spec PR and the code PR.
- AC4, Promise 2: PR 12 closes 7 and 9; issue 7 and PR 12 show 3 runs, issue 9 shows 1. An issue
  whose text says "Closes #3" stays its own ticket. A PR whose real closing line names 214, with
  an example closing line for 3 in a fenced block (also one holding a shorter fence), in an HTML
  comment and as indented code (also written as a list item), counts for 214 and writes nothing on
  3. A closing line counts in each of these: a list item nested four spaces in; after a comment
  that holds a line of three backticks; after a line that starts with inline triple-backtick code;
  after a comment mark quoted in backticks or left unclosed inside a sentence; after a single stray
  backtick with another one further down; directly inside a `<details>` tag; and underlined with
  `---`. A closing line below a fence or a line-starting comment that is never closed does not
  count. A closing line naming a PR, a missing number (404) or a deleted issue (410) is skipped.
- AC5: an architecture report issue, an onboarding issue and a PR closing no issue each show
  `1 run`.
- AC6, Promise 1: an interview run, then a failed and a stopped one, locally and as on GitHub:
  one status comment, `1`, `2`, `3 runs`. One test per writer, and one that fails when a module
  uses `format_record` without `post_run_record`.
- AC7, Promise 7: the line survives "Waiting for you" and "Stopped", and a run after the merge
  raises it.
- AC8: three runs of $0.004 show `estimated cost $0.01`.
- AC9, Promise 5: the spec's four runs give the full note; one run with no cost shows no cost
  figure.
- AC10, Promise 4: a product page step and a plugin failure are counted with no note.
- AC11: 6 records and no line, then one run: `7 runs`; a second merged ticket is untouched.
- AC12, Promise 9: the reading of one PR's comments is refused: old line kept, or none; exit code
  unchanged; the exact message in the log. A failed App token and a refused write likewise.
- AC13: records with `usage_on` show their time and only the turns note, also with no holder
  record.
- Promise 8: a record posted by the App is followed by a write with the same client; one posted by
  an approver is followed by a write as the App, or by the reason when there is no token or key.
  The failed interview is tested with only the variables of that job's step (`GH_TOKEN`,
  `VIDHI_AGENT_SLUG`, `HARNESS_OWNER`, no agent token or key) and shows the failed run counted.
- Promise 10: a shown draft, then a new status comment, then the create command still creates the
  issue; an issue interview run that leaves only a status comment is seen as silent.
- Promise 11: Claude gives no final message in a team step: no record and no status comment change.
- Promise 12: no test, a documentation change; the reviewer checks it.
- Promise 13: `harness-review totals` counts a failed review's record, also the one left when the
  plugin did not load (it has no link to the run), and run twice writes the same line once. A test
  reads `review.yml`: the job runs with `always()`, checks out only the default branch, gets no
  Claude secret, and no job that runs Claude there has `issues: write`.
- Promise 14: a test reads `step.yml` and `architecture.yml` for the read access; it and the
  `review.yml` test stay red until the owner applies the files. The ADR: no test, the reviewer
  checks it.

## Contract

Two new GitHub reads:

- `closing_lines(number)`: `GET /repos/{repo}/issues/{number}`. Returns whether it is a PR and the
  numbers it closes (empty for an issue), or nothing when GitHub answers "not found".
- `closers(issue)`: the PR list, giving each PR that names the issue and all numbers it closes.

Run records and their hidden fields do not change.

## Changes

- `core/ticket_totals.py` (new): `Totals` (runs, seconds, turns, cost, and the number of runs
  missing each), `add_up(records)`, `totals_line(totals)`.
- `core/status_comment.py`: compose the body with a totals line, read the line out, and
  `is_status` (moved from the service).
- `core/github.py`, `adapters/github_rest.py`, `adapters/github_files.py`: `closing_lines`,
  `closers`, and the reading of closing lines that leaves out examples.
- `services/ticket_totals.py` (new): `post_run_record(context, number, record, log)`,
  `update_totals(context, number, writer, log)`.
- `services/status_comment.py`: `set_totals(context, place, line, log)`; `show` keeps the line.
- `services/run_step.py`, `page_status.py`, `plugin_record.py`, `interview_record.py`,
  `interview_failed.py`: post through `post_run_record`. The interview's client type becomes the
  full GitHub client, which the command already passes.
- `core/interview.py`: `status` joins the bookkeeping kinds, and the check becomes public.
  `services/interview.py`: the silence check uses it.
- `config/wiring.py`: `app_context(context)`, the context that writes as the agent App.
- `cli/review.py`: `harness-review totals --pr N`.
- Workflows (owner's answer 1a): `review.yml` gets a job `totals` (`needs` the review,
  `if: always()` when a review was decided, its own token with `issues: write`); the interview,
  onboarding and architecture review jobs get `permission-pull-requests: read`. The agents cannot
  write workflow files, so the engineer posts the exact text and the owner applies it.
- `docs/adr/0013-...` (new): the second token after the automatic review.
- `docs/system/architecture.md` and `technical-design.md`; `docs/product/metrics.md` rows MET-34
  to MET-38 move to built.
- New dependency `markdown-it-py` (in `pyproject.toml` and `uv.lock`, where it already is as a
  dependency of `rich`): it reads PR descriptions so that examples are not taken as closing lines.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
