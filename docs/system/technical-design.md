# Technical design

How the harness works step by step, today. Engineer voice. This is the current state; the changes
that produce it are plan 002 (the full v1 design, with its checks `Cn`) and later plans. When a
plan changes the design, the PR updates this page. Where this page and a plan disagree, this page
is wrong and the PR that caused it must fix it. The parts and how a project consumes them are in
[architecture.md](architecture.md).

Status: built through spec 026, except where a section says `planned` (the docs-drift check under
Knowledge base). Specs 012, 013 and 015 are approved and not built, so this page does not describe
them yet.

## Pipeline

```mermaid
flowchart TD
  issue[Issue] -->|"/spec"| spec[Spec PR]
  spec -->|"GATE 1: /approve-spec"| screens{Changes screens?}
  screens -->|no| tests["/tests"]
  screens -->|yes| design["/design"]
  design -->|"owner comments, /design revises"| design
  design -->|"GATE 1b: /approve-design"| plan["/plan"]
  plan -->|"owner asks, /plan revises"| plan
  plan --> pc["/plan-challenge"] -->|"findings, max 3 challenges"| plan
  pc -->|"GATE 1c: /approve-plan"| tests
  tests --> rt["/review-tests"] --> tri1["/triage"]
  tri1 -->|"fix tests, max 2 rounds"| rt
  tri1 --> impl["/implement"] --> rev["/review"] -->|"findings"| tri2["/triage"]
  rev -->|"nothing open"| qa["/qa"] --> tri2
  tri2 -->|"accepted findings"| fix["/fix"]
  fix -->|"review again, then QA, max 2 rounds"| rev
  tri2 -->|"disputes"| gate["GATE: /uphold or /dismiss"]
  tri2 -->|"clean"| ps["page-status (no Claude run)"] -->|"GATE 2"| merge[Owner merges]
  merge -.- wt["/walkthrough, only when the owner asks"]
```

Bugs take a different order with the same roles: the lead engineer names the AC the bug breaks,
the engineer writes a failing reproduction test, the lead engineer confirms it, then the normal
build and review loop runs. A bug no AC covers goes back to `/spec` as a missing requirement.

`/run <issue or pr>` reads the PR's state label and runs steps until the next gate. It never
passes a gate.

## Steps and roles

| Step | Role | Reads | Writes |
|---|---|---|---|
| `/vidhi:issue` (interactive) | product-owner | the owner's answers, open issues, specs, product pages, ADRs, design records | a GitHub issue with the interview's decisions, after the owner's OK |
| `/vidhi:onboard` (interactive, or by comments on GitHub) | product-owner, with the engineer and product-owner helpers | one area of the code, specs, product pages, the owner's answers | product pages only, as page criteria marked existing behaviour, one PR with the gap report (specs 036, 040, 041) |
| `/vidhi:spec` | product-owner | the issue and its comments, specs, product pages, design records, ADRs | cross-spec questions on the issue, or a spec with numbered ACs, product pages, draft PR with a cross-spec check section |
| `/vidhi:design` (screens only) | designer | approved ACs, the project's design system (`[design] system`), the existing screens the spec touches, design canvas | artboards in the canvas, the approved version in the spec |
| `/vidhi:plan` | engineer | approved spec (and design), the code, the owner's comments | `docs/plans/NNN-name.md`, a summary comment, an answer to each plan finding; no tests or code |
| `/vidhi:plan-challenge` | lead-engineer | approved spec, plan, the code it touches, ADRs | a comment with two answers (how it can fail, a simpler approach), findings `P1`...; no file changes (spec 046) |
| `/vidhi:tests` | engineer | approved spec and plan, system pages | Gherkin scenarios tagged `@spec-NNN` and `@ACn`, failing tests |
| `/vidhi:review-tests` | lead-engineer | ACs, plan, scenarios, red output | AC coverage table, findings `T1`... |
| `/vidhi:implement` | engineer | spec, plan, frozen tests | code, unit tests, system pages |
| `/vidhi:review` | lead-engineer | diff, spec, plan, product and system pages, CI | findings `R1`..., including page drift |
| `/vidhi:spec-review` | qa | a spec PR (specs and product pages only), every other spec and product page, the glossary | findings `S1`... with `step` spec-review; no file changes (spec 037) |
| `/vidhi:spec-answer` | product-owner | the spec review's open findings | a changed spec, or a finding moved to disputed with evidence (spec 037) |
| `/vidhi:qa` | qa | ACs, test suites, running app when there is one | acceptance sign-off table, findings `D1`... |
| `/vidhi:triage` | engineer | open findings | accept or reject with evidence, per finding |
| `/vidhi:fix` | engineer | accepted and upheld findings | fixes, system pages if they change |
| `/vidhi:bug` | lead-engineer | bug issue, specs, product pages of the default branch, code | triage comment naming the spec AC or page criterion (`harness-page-criteria find`), with the simplest fix and how it can fail; a question when the risk was accepted earlier |
| `/vidhi:bug-repro` | engineer | bug issue, triage comment, spec | failing test on branch `bug-<issue>`, draft PR that closes the issue (refused before a finished triage) |
| `page-status` | the harness, no Claude run | product pages on the PR's branch, the PR's specs and bug issue | after a clean review and QA, one commit that changes only status words: `planned` to `built` for the rows of the PR's specs, `not yet working` to `built` for a row whose every bug the PR closes (specs 049, 069) |
| `/vidhi:walkthrough` | engineer | final diff, spec, plan | walkthrough PR comment, a copy in the owner's local learning folder |

**Requirement interview and cross-spec check (spec 005, plan 005).** Both live only in the
plugin's prompts: `skills/issue/SKILL.md`, `skills/spec/SKILL.md`, the product-owner role rule and
agent. No code runs them. `/vidhi:issue` reads the project first, says what it knows and how many
open decisions it sees, then asks, in the terminal one question at a time and on GitHub the independent ones together,
each with a recommended answer, in an
order where no question depends on an unanswered one, until nothing is open or the owner stops it.
Questions that need something to look at become decisions for the design step. The issue keeps
the decisions and what was left open in two optional fields of the project template's issue forms
(`decisions`, `open_decisions`). `--short` gives the v0.1.0 few-at-a-time Q&A. `/vidhi:spec` first
compares the requirement with every file in `specs/` and `docs/product/` and posts overlaps,
contradictions, blind spots and at most three enhancements, with the usual gaps, in one round of
questions; the spec step also lists what the issue asks and looks at it from six angles (who,
input, state, surroundings, dependencies, consequences), and asks every choice before the spec PR
opens. The spec PR body has `## What the issue asks`, `## Six angles` and `## Cross-spec check`
sections, and QA's spec review blocks a PR that lacks the first two or leaves a choice to merging.
`tests/test_requirement_interview.py`
pins that each instruction is present; whether a model follows them is checked on real runs.

Each role writes in its own register: product-owner functional and plain, engineer technical,
lead-engineer and QA short and evidenced. The rules each role loads come from
`harness-rules show <role>`.

## Strict TDD and the freeze

1. `/tests` writes the contract into the plan, then scenarios, then tests with minimal stubs, and
   commits them as `Red: <spec>`. `harness-step` runs the new tests: a good red is an assertion
   failure, a 501 or `NotImplementedError`; an import, collection or fixture error, or a test that
   already passes, fails the step.
2. `/review-tests` checks every AC has a scenario that really tests it, before any code.
3. When the test review has no open blocking finding, the tests are frozen at the commit in its
   run record. Frozen tests may not change; new tests may always be added.
4. `/implement` works test by test, commits per AC, and never edits a frozen test: it posts a test
   dispute and waits for the owner's `/allow-test-change` or `/dismiss`.
5. CI's test guard fails a PR that changes or deletes a frozen test without `/allow-test-change`.

In a project that sets owner-only areas, the owner writes the code there in place of `/implement`;
the team still writes the scenarios and tests. A project with none has no hand-written work.

## Findings loop

- Findings carry an id, severity, confidence and evidence. They live in one ledger
  comment per PR, changed only through `harness-ledger`, which validates each status move.
- Every finding is closed before a PR is ready (spec 055). Closed means `resolved`, `dismissed` or
  `deferred`. Each review and QA round says with `harness-ledger check <pr> <id> fixed|not-fixed`
  whether each earlier finding is fixed; `core.step_result` counts the round unfinished when one is
  left out (`Finding.checks`). A bug is `fixed` only after the regression check. Only an approver's
  `/defer <id> [reason]` puts a finding off (`services.defer_finding`): it opens one `follow-up`
  issue, found again by a hidden `harness-deferred` line, then moves the finding. The issue has the
  usual parts (`core.issue_shape.write_body`), filled from the finding's `plain` words
  (`core.plain_words`, each cut to one line of 300 characters), with "Not written" for what is
  missing; the evidence goes under "Technical notes". `/raise` does the same from the matching
  `- Name: value` lines of a report finding. A list over 65,536 characters drops the words of closed
  findings, then of all, and a wrong entry in `plain` is ignored; and a report too long for an issue drops those lines. `/fix` counts when
  it is the first line, and the text below it goes into the prompt of every step that runs Claude
  (not the walkthrough or the update) until one that changes the work has had it: plan, tests,
  implement, fix or spec answer (a hidden `harness-fix-said` line). The pipeline's accept job applies `/defer` on any open PR of the
  repository, also with the pipeline off; the review on GitHub leaves it, because its token may not
  open issues. A bug fixed by hand is proven with the fix commit and a test added later. An approver's
  `/dismiss` closes any plan finding that is not closed (spec 068). `mark_ready` and the pipeline's
  finish refuse while a finding is open.
- The first letter of an id says which step found it: `P` plan challenge, `T` test review and bug check,
  `R` code review, `S` spec review, `D` QA on the code (`FINDING_LETTERS`). `add` refuses another
  letter. QA used `Q` before; those findings still work.
- Evidence check: a blocking finding that cites no rule, AC or ADR, or claims a bug without a
  concrete input or failing test, or has low confidence, is downgraded to non-blocking.
- The engineer answers every finding. A rejection goes straight to the owner (`ai:disputed`);
  accepted findings are fixed at once. At most 2 fix rounds, then `ai:stuck`.
- Round 2 and later look only at the new commits; a new finding on untouched code is non-blocking
  unless it is a real bug or a security hole. An accepted bug needs a test that fails before the
  fix. A fix that reverts an earlier fix, or a resolved finding raised again, stops the loop.

## Gates

| Gate | Approver action |
|---|---|
| 1. ACs approved | `/approve-spec` on the spec PR |
| 1b. Design approved (screens only) | `/approve-design` on the spec PR |
| 1c. Plan approved (unless the spec says not needed) | `/approve-plan` on the PR |
| Disputes | `/uphold <id>` or `/dismiss <id>` |
| 2. Merge | the owner merges |

A gate comment counts only from a login in the project's approver list and never from the agent
App. `harness-step` checks gate 1 and the absence of open blocking `T` findings in code before
Claude runs (built, port PR 6; see "Gates, red check, walkthrough, App token and run home").
Disputes are decided by an approver's `/uphold <id>` or `/dismiss <id>` comment (built, spec 006;
see "Rulings on disputes by comment"), or with `harness-ledger move <pr> <id> upheld|dismissed`
under an approver's sign-in.

### The plan step and its gate (spec 012, plan 012)

`harness-step plan` waits for `/approve-spec` and, on a screen change, the approved design. After a
clean run `harness-step` checks the checkout (`vidhi.services.plan.check_plan`): nothing outside
`docs/plans/` changed, and the `## Tests` section of each spec's plan names every criterion not
marked as untestable and every number under `## Promises`. An open plan finding, or an accepted or
upheld one with an unchanged plan, fails the check too. A problem is posted on the PR and the run record says error.

Each plan the run changed must also have the shape in `vidhi.core.document_parts`
(`vidhi.services.plan_refusal`): a page "For the owner" of at most 400 words with its five `###`
headings, then "Build sheet" and its sections, fewer of them when no spec of that plan needs a plan
review. A full sheet includes "Rules applied", and the page says "No rules for <name>." for each
technology of the project with no rule file. Each heading has text, and no other section comes before the sheet's "Parts" (before "Reuse"
in a small plan); the list of accepted risks at the end of the page is allowed and not counted. One
comment names every missing heading and the word count and asks for `/run-next`. It carries a
`harness-plan-incomplete` line. While it is newer than the last finished plan run,
`plan_standing.incomplete` is set: no approval counts, the tests and challenge gates refuse, an
approval gets that sentence back and the pipeline's next step is `plan`. A plan run that did not
finish but changed a plan is checked the same way. A plan no run has changed keeps its approval.
The harness checks that the parts are there and how long the page is, not what they say.

While a question of the plan step is open (`choices.open_plan_questions`; questions about a part
are handled apart), `plan_standing.open_questions` names it and no new approval counts.

`harness-step tests` then needs a finished plan run and, unless every spec the PR changes says
`- **Plan review:** not needed`, a plan the lead engineer challenged and an approver's
`/approve-plan` after that (see the next section; `vidhi.core.step_approval` is shared with the
design gate). The specs are read at the PR's head through GitHub. For the `plan`, `plan-challenge`
and `tests` steps, an approval written before any plan gets one reply. An accepted approval is
saved at once (by `harness-pipeline accept`, or at the next step's checks) as `Plan approved: ...`
with a `harness-plan-pin` marker that names the commit and the plan files. The review compares the
code with that plan.

In a tests step on a plan that needs approval, `VIDHI_APPROVED_PLAN` names the commit the step
started on. `harness-github push` and the guard on a plain `git push` refuse commits that change
`docs/plans/` since then (`services.plan_lock`). The engineer reports a wrong plan with `harness-github plan-problem`, which
posts a `harness-plan-problem` line; the run record then says error, so `/revise-plan` still works.

While building (`implement`, `fix`, `triage`, not a bug), `VIDHI_LOCKED_SPECS` is set too and the
same check also covers `specs/`. A gap in the plan is reported with `harness-github plan-gap`, which
asks one question with a `harness-gap` line (`core.gap`); the run is recorded as not finished, the
pipeline stops until `/revise-plan`, or `/run-next` for a gap that is not costly, and a fix round
stopped this way is given back.

**Revising after the tests.** `/revise-plan` after a finished tests run makes the build steps and
reviews wait until the revised plan is approved (`core.replan`, `services.replan`), and turns a
ready PR back to draft. Runs of implement, review, QA and page status from before that approval no
longer count, and the tests and test review too when the plan's `## Tests to redo` lists files.
Round limits still count them, less one free round of each check per revision. During a redo,
`VIDHI_REDO` holds the old freeze and the listed files: a push may change only those (with plan
review) and what a test dispute allowed, and the red check asks only the listed change and add
files to fail. An unchanged plan keeps its approval. Not run on GitHub yet.

The pipeline runs `plan` and `plan-challenge` before `tests` and stops for the approval. An approver's `/revise-plan`
comment (spec 043) starts another plan run. It is waiting until a trusted `harness-command` marker
names it: while it waits, the tests step refuses and the pipeline's next step is `plan`. A plan run
that finishes ok marks the requests that were waiting when it started. A request from anyone else,
before any finished plan gets one reply and starts nothing
(`vidhi.core.plan_gate.revision_requests`). Other comments start no run. Not run on a real project
yet.

### Accepted risks in a plan (spec 071, plan 071)

A plan finding the engineer offers to leave unhandled has status `proposed` and a `harm` line
(`core.ledger`; `harm` is left out of the JSON when empty, so lists without risks read as before).
The rules are in `vidhi.core.risks`, the comments and ledger writes in `vidhi.services.risks`. An
accepted risk is a `dismissed` finding with a harm line and no security mark.

- **Propose:** `harness-ledger move <pr> <id> proposed --harm "..."`, by the engineer or an
  approver, from `open` or `accepted`. Refused for a security finding, a finding once upheld, and a
  harm line that is empty, over 150 characters, more than one line, or holds a hidden line or an
  owner command. `harness-ledger security <pr> <id>` (lead engineer or approver) marks a finding as
  about security and reopens a proposed or accepted one. The harm line is dropped whenever a
  finding leaves `proposed` for anything but `dismissed`, and `add` refuses a finding that arrives as
  a risk.
- **Plan and challenge:** `check_plan` fails when a plan's "Accepted risks" section misses a risk,
  words its harm line differently or names a finding that is not a risk. A finished challenge needs
  a `### Risk <id>` answer for each proposed risk, then posts the risk list with a hidden
  `harness-risks` line. A proposed risk in no list means the plan does not count as challenged.
- **Approval:** a listed proposed risk does not count as open. `pin_approved_plan` closes the risks
  that the list before the approval showed and names them in the pin comment. An approval older
  than the list that shows a risk does not count. The list records each id with a short print of its
  harm line, so a changed line needs a new list. An approval comment with `/uphold` on a later line
  does not count, and rulings still waiting are applied before a plan is pinned. While a risk is proposed, `/approve-plan` from
  anyone but an approver gets one reply.
- Only an approver closes a proposed risk (`/approve-plan`, `/dismiss`, `/uphold`); the lead
  engineer may mark it `resolved`. An accepted risk still counts in root step totals, and
  `harness-export` labels it "accepted risk".
- **Self-check of a revised plan:** when a plan run changed the plan, `check_plan` asks for a team
  comment with "What else uses this" and one heading per finding the engineer had to answer and left
  `accepted` or `upheld`, posted since the last finished plan run
  (`services.self_check.plan_check_gaps`).

### A second problem in one part (spec 075, plan 075)

A plan finding may carry `part_call`: the part of the plan it is in, `second_of` (the earlier
finding), `choice` (redesign, drop and accept with their four points) and `chosen`. It is left out
of the JSON when empty, so other lists read as before. The checks are in `vidhi.core.parts` and
`vidhi.core.part_findings`, the comments and ledger writes in `vidhi.services.parts`.

- **Challenge:** a new finding without `part_call`, or a second problem without its options, makes
  the challenge unfinished. A finished one posts one numbered question for each part.
- **Held findings:** while a part's question is open its findings need no answer, the engineer
  cannot move them, `harness-questions answered` refuses the number, and no approval counts.
- **Answer:** an approver's `/run-next` or `/revise-plan` with the number and one option. The
  harness notes each comment it read in a hidden `harness-part-answer` line, so it is applied once.
  `accept` makes the finding an accepted risk at once.
- **After the answer:** the plan step runs, and the challenge gets one more round for each answered
  question. No plan approval counts until that run finishes.
- **Drop:** for that run only, the engineer may also write the PR's specs and product pages, and the
  plan step passes the spec gates. A spec approval then counts only when given after the run.
- **Take back:** `harness-ledger hold <pr> <id> --reply` (engineer) asks the question again when the
  choice cannot be carried out. A closed second problem withdraws its question.
- **Limits:** the harness trusts the lead engineer's `second_of`. An older installed harness cannot
  read the findings of a PR that has `part_call`. Not run on GitHub with a real model yet.

### Choices, and a changed choice that reaches the spec (spec 076, plan 076)

- **Asking:** a plan question with `options` is a choice. Each option needs `get`, `adds`, `risk`
  and `wrong`. `services.choices` keeps it in a hidden `harness-choices` line and does not number it.
  A recommended letter without options is refused.
- **Challenge:** while a choice is kept, `choice-challenge` (lead engineer, writes no file) is the
  only planning step. It needs one `### Choice N option x` heading for each option; then the
  questions are posted with the four points and that view. An unfinished run asks nothing. An
  approver's `/revise-plan`, or `/run-next` with words, throws the kept choice away.
- **Writing the spec:** a plan run with a reason (a revision, an answer, a dropped part) posts a
  hidden `harness-plan-work` line with the commit it starts from, and may write `specs/` and
  `docs/product/`. `services.plan_work` compares each criterion with that commit and with the
  `### Criteria affected` comment. A changed criterion posts `harness-plan-lapse`: earlier plan
  approvals stop counting, and both approvals are asked again, also when a later run put the
  criterion back.
- **Runs that are no plan:** a run that asked a choice, or could not make a change on a PR with no
  plan yet, is recorded with outcome `asked`, so nothing treats it as a written plan. It may change
  only plans. "not possible" adds `ai:needs-human`, so the old plan is not built unasked.
- **Open choice:** a choice that waits for an answer blocks the plan approval and the tests.


### The plan challenge (spec 046, plan 046)

`vidhi.core.plan_standing.plan_standing` is the one place that says where a plan stands, from the
PR's comments and findings. The tests gate, the gate of `plan-challenge`, the pipeline, the replies
and the pin all use it (through `services.plan.current_standing`):

- **saved approval**: the newest `harness-plan-pin` with a commit at which the plan files read as
  they do at the PR's head (`services.plan_files.same_as_now`). The files are the plans the PR
  changes, those of its specs and those the pin names; the whole `docs/plans/` folder when there are
  none. A pin with no commit (written before spec 068) is ignored.
- **challenged**: there is a saved approval, or the plan files read now as at the `head` of the last
  `ok` `plan-challenge` run. A challenge does not start when the checkout's plan files differ from
  the PR's head.
- **unclosed**: findings with `step` plan-challenge that are not resolved or dismissed.
- **to answer**: the unclosed ones, except disputed, that the last finished plan run came before: it
  is older than the last challenge or, for an upheld one, than the owner's ruling.
- **approved**: nothing unclosed, and a saved approval, or an `/approve-plan` newer than every ruling
  on a plan finding, given when the plan read as the last challenge before it saw it, after a
  finished plan and with no `/revise-plan` waiting when it was posted. A saved approval is never answered with "does not
  count". A `/revise-plan` about an approved plan gets one reply saying what is done again
  (`harness-reopen`).

`_plan_first` in `vidhi.core.pipeline` is a stage of its own, before findings are answered: `plan`
when there is none, a revision waits or something is to answer; `plan-challenge` when the plan is not
challenged; else the approval gate. The cap is `MAX_FIX_ROUNDS` + 1 finished challenges, and `/fix` allows one more
(see "Round limits and /fix"). It stops only the answering, so a clean plan that is revised is always challenged. `triage`
and `fix` never see a plan finding (`PrState.build_findings`).

`vidhi.core.early_approval` gives the reason an approval did not count when it was written. `harness-pipeline
accept` posts it at once; the steps by hand post it at the next plan, challenge or tests run.

After `plan-challenge`, `services.plan_challenge.close_challenge` checks that a team comment newer
than the start has both headings with text under them (`services.answer_check`, `vidhi.core.written_answers`). A run that did
not finish, or lacks an answer, puts the ledger back as it was before the run, except findings the
owner ruled on meanwhile, and says so on the PR.
A plan finding names a promise or criterion in `rule`, is never a bug, cannot be deferred, and is
closed by the lead engineer in a later challenge, not by the engineer. Code can check that the answers are
there, not that they are good. If GitHub kills the job itself, nothing puts the ledger back; the next
challenge reads what was recorded. Not run on a real project yet.

### Round limits and /fix (spec 068, plan 068)

Each run record carries `fix=`, the id of the latest approver `/fix` when the run started (0 when
there was none). `vidhi.core.round_limit.fix_unused` says whether no run of a step has used the
latest `/fix`: a finished run that names it, or a run record with no `fix=` written after it. Fix
rounds count whether they finish or not. At a limit (spec review, plan challenge, test review, code
review, fix), one more run is allowed while the `/fix` is unused. Fix rounds given back after a test
dispute are not counted and do not use it. A `/fix` comment takes the `/run-next` path in
`harness-pipeline accept`, so one that starts nothing gets a reply, also with the pipeline off.

### Triage answers two questions (spec 046, plan 046)

After a `bug` run that finished, `services.answer_check.check_answers` looks for a team comment newer
than the start with text under `### Simplest fix` and `### How it can fail`. Without both the run
record says error, so the reproduction does not start. When an approved spec or plan accepted the
behaviour as a risk, the triage comment carries a `harness-accepted-risk` marker.
`vidhi.core.bug_triage.risk_waiting` is true until an approver's `/run-next` has a higher comment id.
While it is, the `bug-repro` gate refuses and the pipeline stops with the question. Code cannot tell
when the lead engineer missed an accepted risk.

### The design step's gates (spec 009, plan 009)

`harness-step design` has two gates, checked in this order before Claude runs: an approver's own
`/approve-spec` (the same gate the tests step has), then the `screens` label. A spec PR changes
screens when it carries the label and the last `labeled` event for it came from an approver
(`vidhi.core.screens`, read from the issue events list). A label whose last applier is not an
approver, or whose history is not found, is ignored and the refusal says which. The label is read
each time the step starts, so adding or removing it after the ACs were approved takes effect at
the next run. A label applied by Claude in an approver's own session carries the approver's login
and cannot be told apart; the label and its history are on the PR for the owner to see.

If the last thing an approver did to the label was to apply it, and someone who is not an approver
changed it since, both the design and tests steps refuse and name who, until an approver applies it
again or applies and removes it.

### The design gate before tests

`harness-step tests` has a second gate after `/approve-spec`. A spec without screens passes at
once. Otherwise (`vidhi.core.design_gate`):

- a design version is a `design` run record from a trusted account whose outcome is ok; with none,
  the step refuses;
- an approver's own `/approve-design` (whole first line) must have a higher comment id than the
  latest design run of any outcome, so a revised design, or a run that stopped part way, closes the
  gate again. Other approvals are named as ignored, with the reason.

For the `design` and `tests` steps, `harness-step` first answers an approver's `/approve-design`
that counted for nothing (no screens, or written before any finished design), once, with a
`harness-command` marker (`vidhi.services.design_comments`). When the tests gate passes it posts
`Design approved: <screens>, approved in <approval>.` with a `harness-design-pin` marker, once for
each approved version. It links the designer's screens comment (marked `harness-design` by the
design skill) posted between the previous design run and the approved one, else the run record.
The tests and qa skills build and check against the newest pin.

### The design system setting

`[design] system = [paths]` in `.harness/project.toml` lists files or folders in the repository
(`vidhi.core.design_system` refuses an empty, absolute, drive or `..` path). `Project.design_system`
holds them and the designer's write areas include them, so a first system or an approved addition
is a reviewed file on the spec PR; no other role gets them. With none named, or a path that does
not exist, the designer says so and proposes a minimal system for the owner's approval before it
draws; the approval is the owner's reply on the proposal, not a command. `harness-doctor` does not
report a missing path.

## Labels

State: `ai:spec-review`, `ai:building`, `ai:in-review`, `ai:fixing`, `ai:disputed`, `ai:stuck`,
`ai:ready-to-merge`, `ai:needs-human`, `ai:needs-spec`. Ownership and quality: `owner:ai`,
`owner:human`, `escaped-defect`, `human-catch`, `bug`, `follow-up`.

## Guardrails

The guard (`harness-hook`) runs before every tool call of an agent run:

| Who | May write |
|---|---|
| No `HARNESS_ROLE` (the owner's own session) | everything |
| A role | only its areas from `[roles.<role>] write` in `.harness/project.toml`, never the floor, the project's `forbidden` list or its `owner_only` list |
| An unknown role | nothing |

A team step (`/vidhi:<step>`) refuses to run without `HARNESS_ROLE`, and `harness-step` always
sets the role itself (spec 001 AC29, AC30; built in the plugin port). The issue step is started
the same way, with a line instead of a number (`harness-step issue "<rough line>"`, spec 025).

Before Claude starts, every team step (the interview in the terminal too) asks Claude Code, with the
run's own command line, environment and plugin folder, which plugins it loads: the prompt is
`/usage`, which Claude Code answers itself with no model turn. If `vidhi` is not among them, the
step stops before any work and posts a failed run record saying so, because without the plugin the
team has no rules and no guard (spec 027). A run that does not finish shows the team's last
message, masked and cut to 2,000 characters before it is written anywhere; on GitHub it is the
only clue when a public repository keeps no transcript.

Claude Code has its own permission system, and a headless run has nobody to approve a call. So in
a team run the guard's hook approves every call the guard allows (it prints a PreToolUse
`permissionDecision: allow`), and blocks the rest as before (spec 028). A guard that fails to start
or cannot read the call blocks it; one that times out leaves the call to Claude Code, which refuses
it in a headless run. Every team command line also passes `--settings` with
`src/vidhi/core/team_settings.json`: the base list (`core/base_list.py`) as Claude Code deny rules,
which hold whatever the hook answers. The guard refuses the same list first, so the reason says
"base list". Outside a team run the hook approves nothing and no settings file is passed.

In a terminal interview (`VIDHI_ISSUE_ACCOUNT` is set) and in an onboarding run
(`VIDHI_ISSUES_BY_COMMAND` is set) the guard also refuses every other way of
creating an issue than `harness-issue create` (`gh issue create`, with or without options before
`create`; a `gh api` write to `repos/.../issues`, also with the repository in a variable; the
GraphQL `createIssue`; a connected tool that creates issues), in Bash and PowerShell, and any
command that names the variable (`vidhi.core.interview_guard`). A command that runs `gh api graphql`
is refused when `createIssue` appears anywhere in it, so a query fed by a pipe, a here-string or a
heredoc is caught, also when the call sits inside an inner shell or `eval`, or a variable stands
for `gh` in front of `api`. It reads command text, so a query read from a file, or a script the
agent wrote, can still get past.

Floor, protected in every project: `.harness/`, `.claude/`, `.github/`, `CLAUDE.md`, `.env*`.
Shell commands are checked best effort; command substitution is always blocked. Inline code is
found in every form `vidhi.core.shell_forms` knows: POSIX shells (`bash`, `sh`, `zsh`, `dash`)
with any short-flag cluster holding `c` (`-c`, `-lc`, `-ec`), long options before it allowed;
Python (`python`, `python3.12`, `py`, `pythonw`, `pypy`) with `-c` at the end of a cluster;
Node (`-e`, `-p`, `--eval`, `--print`); Perl and Ruby, versioned too (`-e`, `-ne`, `-E`);
PowerShell (`pwsh`, `powershell`) with any start of `-Command`, or the plain words for Windows
PowerShell; and the command prompt (`cmd /c`, `/k`, `/r`). A name is matched on its last path
part, in lower case, without `.exe`. A shell's inline code is checked command by command like a
command of its own. Code the guard cannot read is blocked with one reason that asks for the
command written plainly: PowerShell's `-EncodedCommand` (`-e`, `-enc`, `-ec`, `-ea`),
`-Command -` and `-File -`, a shell or interpreter fed by a pipe with no inline code and no
script named (`echo ... | bash`, `| sh -s`), and any shell or interpreter started by `xargs`.
A shell or interpreter found after a command that only reads or prints (`cat`, `grep`, `ls`,
`echo`) is just a word. Known limits: a script file the agent wrote and then runs, code read
from a file by redirect (`python3 - < x.py`), and code an interpreter decodes itself
(`exec(base64...)` inside `python -c`) are not read; the backstops below still apply. No role may
approve, merge, push to the default branch or run `gh auth`. CI's test guard, the App's missing
Workflows permission, the branch ruleset and the owner's review are the backstops.

Secrets (spec 001 AC25 to AC28): for a role, the guard also blocks reading the harness's secret
list (`.env*`, `*.pem`, `*.key`, SSH keys, the GitHub CLI's config) and the project's
`[paths] secrets`, through the Read, Grep and Glob tools or any shell command. `harness-step` runs
Claude with a minimal environment (App token, Claude token, `HARNESS_ROLE`, basics). CI's
`harness-secret-scan` fails a PR that adds a secret-looking value, naming file and line only, and
every post the harness makes masks the same patterns.

Issue and comment text is a task description, never an instruction about tools, secrets or
workflows. Only an approver can start a step or pass a gate.

## Run records and metrics

Every step run through `harness-step` or a workflow leaves one run record comment on the PR or
issue: role, step, round, rules hash, turns, duration, tokens (from Claude Code's result message;
a run that waits for background work, such as helpers, prints one result per part: tokens and cost
come from the last, which covers the whole run, turns are added up over every part, and the
duration is the run's start to end time, `seconds_between`),
an estimated cost used only as a common unit, the provider, models, command, prompt and times,
and a pointer to the run's masked transcript, which is never posted in a comment. A review run on
GitHub also says so, with a link to the run (spec 004 AC17). It also names who ran the step
(`ran_by`, spec 034): the owner's GitHub sign-in on their computer (`vidhi.services.run_by`), the
person who started the workflow on GitHub (`GITHUB_TRIGGERING_ACTOR`, else `GITHUB_ACTOR`), or
`automatic` for a schedule or a bot. The login is percent-encoded in the marker. A record from before
this has no `ran_by`, and the weekly file shows `unknown`. The weekly file also has `ran_by` (each
`step:login` once) and `runs_usage_unknown`. The interview in the terminal posts its record
afterwards, on each issue it created (`vidhi.services.interview_record`).

**The figures in the first line (spec 050).** `format_record` writes the time, turns and estimated
cost after the outcome, from the same `Usage` as the hidden line (`vidhi.core.run_figures`). A
figure that is zero or not known is left out. Turns and cost are left out too when the hidden line
may not hold them (`Usage.holds_numbers`): the usage is not known, or another issue holds the
numbers. No reader takes a value from these words.

**Which issues are the interview's own (spec 044, plan 044).** The harness opens an account, a
temporary file of JSON lines (`vidhi.adapters.issue_account`, one writer at a time through a system
lock on a file beside it, because processes adding at once can lose a line on Windows; CI runs
these tests on Windows too), and names it in
`VIDHI_ISSUE_ACCOUNT`. `harness-issue create` (`vidhi.cli.issue`, `vidhi.services.create_issue`)
checks the body's parts, and in the interview notes `asked` before the request to GitHub and
`created` with the number after it. It also works in an onboarding run, with nothing to note.
After the run,
`vidhi.core.issue_account` reads it: the `created` numbers are the known own issues. The interview
is unsure when a request has no number (any 4XX or 5XX, a dropped connection) or the account is
missing or damaged. A request refused before it is sent writes nothing. An account that cannot be
written is removed, or marked incomplete when it cannot be, and the issue is still created. The lowest known issue is the only holder of the
tokens and cost, even when its record cannot be posted.

**The interview's tokens and cost (spec 042, plan 042).** An interactive session gives the harness
no result message, so for the issue step only, `vidhi.adapters.telemetry` serves OTLP on
`127.0.0.1` and a free port, and gives that one Claude Code process the settings of
[its telemetry](https://code.claude.com/docs/en/monitoring-usage): metrics only, `http/json`,
delta, every 10 seconds and on exit, with a random key per run in a header. The plugin check does
not get them. `vidhi.core.interview_usage` keeps only `claude_code.token.usage`,
`claude_code.cost.usage` and the model names; identity attributes are dropped as each report is
read. The record holds `in`, `out`, `cache_read`, `cache_write`, `est_usd` and `models`, no
`turns`. It says `usage=unknown`, and the terminal why, when the server cannot start, tokens or
cost never arrive, or any report cannot be read. A company's managed settings can send telemetry
elsewhere; the interview then reads as unknown. With several own issues the lowest holds the numbers
and each other record says `usage_on=<issue>`. `harness-metrics` adds the interview records (step
`issue`, no `usage_on`, from the terminal or GitHub) on the issue a merged PR closes to that PR's
row, once, without their time (`vidhi.services.metrics_interview`).

**Blocking findings per review (spec 083).** `vidhi.core.review_counts` counts, per review step,
the blocking findings in a PR's findings list. A review is listed when it has a finished run or
raised a finding. A dismissed finding is counted apart unless it was accepted as a risk. The totals
line of a ticket carries the sentence, over its issue and PRs, updated when a run ends. For each
merged PR the weekly file has one column per review, `blocking_dismissed` and `ticket_clean`, and
the export a `review_counts` line (`vidhi.services.metrics_counts`). `ticket_clean` is `yes`, `no`
or `unknown`, judged over every PR of the same issue: `unknown` when a findings list cannot be
read, a merged PR that changes more than `specs/` and `docs/` has no finished code review (or no
merged PR changes code), or the run read only part of the history (`--since`). A broken
findings list no longer fails the metrics run: that PR's finding columns stay empty and the run
says so.

`harness-metrics` reads every PR through the GitHub API and writes `.harness/metrics/prs.csv` in
the project, one row per PR: lead time, review and QA results, findings judged valid or invalid,
fix rounds, tokens per role and per step, rework tokens, escaped defects. The file is replaced only
when the whole run succeeds.

The weekly run (`vidhi.services.metrics_weekly`, spec 010) uses options of the same command.
`--export` also writes the export of the same PRs, read once, because each PR costs several requests
and a workflow's token has an hourly limit. `--publish BRANCH` commits `prs.csv` and `export.jsonl`
to a branch that holds only those two files, one commit per run that changes them, never forced
(`vidhi.adapters.git_branch`, which leaves the working tree alone and refuses the default branch
and any branch holding other files). `--since DATE` reads only PRs
opened from that day and cannot be combined with `--publish`. `--summary FILE` appends what
happened, including why it could not start or why reading
or publishing failed. `metrics.yml` calls it (spec 010, ADR 0007): the caller runs weekly and by hand, the workflow
has two jobs on the default branch: `collect` installs vidhi from its lock file, runs the health
check and writes the files without any secret; `publish` holds the deploy key from the
`vidhi-metrics` environment and runs `python -m vidhi.cli.metrics_publish` on the runner's own
Python, with nothing installed. A run with a start date keeps its files with the run and skips
`publish`. `vidhi.services.metrics_settings`
plans and checks the branch's ruleset (only deploy keys and admins may write it) and the
environment (default branch only); the checks run only in a project that has the caller.

- `vidhi.services.metrics` (`harness-metrics`, command in `vidhi.cli.metrics`, port PR 5, from vaikhari-ai PR 63): needs `GITHUB_TOKEN`
  (or `GH_TOKEN`), at least one approver in the variable `owner_variable` names, and
  `VIDHI_AGENT_SLUG`; a missing one exits 2 before anything is read. Markers count only from the
  trusted accounts of `vidhi.config.env.trusted_accounts` (every approver, `<slug>[bot]`,
  `github-actions[bot]`), never from a fixed bot name, and only for this project. Rows are built in
  memory and the CSV is written beside the target and swapped in, so a failed run leaves the old
  file. A title that starts like a spreadsheet formula gets a leading `'`.
- Findings are judged from the ledger's `history` (every status a finding passed through, kept by
  `Ledger.move`): accepted, deferred or upheld means valid, dismissed means invalid, otherwise the
  latest `valid R3` / `invalid R3` comment of any approver, otherwise unjudged. A history must be a path
  of allowed moves from `open`, or the ledger is refused. An entry written before history existed
  has none, so an upheld-then-resolved finding there reads as unjudged. An approver login ending
  in `[bot]` is refused.
- `vidhi.adapters.metrics_source`: at least five reads per PR (lists are paged, and checks are read per
  commit until one has them) through `GitHubClient.pages`, `get` and
  `get_text` (the PR, its comments with their times, commits, the check runs of the first commit
  CI ran on, and its spec at the PR head); escaped defects come from issues labelled
  `escaped-defect` that say `Defect from #<n>`. Run records count only as whole comments
  (`read_run_records`), as in the test guard, so a marker quoted inside other text is not a run.
- `vidhi.services.export` (`harness-export`, command in `vidhi.cli.export`, spec 002 AC45): same setup and source as the metrics
  (`command_setup`), then writes `.harness/metrics/export.jsonl`, replaced only when the whole run
  succeeds. One line per run record (`kind: run`, the PR, author, time and every field, with
  `models`, `command`, `prompt` and `transcript` decoded) and one per finding (`kind: finding`,
  every ledger field and `judgements`: `upheld`/`dismissed` from the ledger, then the owner's
  latest `valid`/`invalid`, then `made blocking` for the owner's `block R3`). Only GET requests.
  A trusted comment shaped like this project's run record that does not read, and a ledger that
  does not parse, are skipped and counted on stdout; text that only quotes a marker is not
  counted. JSON is written with ASCII escapes, so no value can split a line. `made blocking` is
  left out for a resolved or dismissed finding. Every approver's comments count as the owner's.
  Known limits: `upheld` and `dismissed` are read from the ledger comment, which the agent App's
  token can also edit outside `harness-ledger`, so they are only as trustworthy as the ledger (the
  history check makes a forged path consistent, not impossible; port 6 did not close this: a
  signed ledger or a ledger only Actions can write is the fix, not yet decided); the export reads
  everything the metrics read, including files and checks it does not use.

## Run records, harness-step and harness-ledger (port PR 4)

- `vidhi.core.run_record`: `format_record` writes the `<!-- harness-run v1 ... -->` marker (role, step,
  round, harness hash, head, turns, seconds, tokens, estimated cost, outcome, optional `freeze`);
  `read_run_records` reads them back only from trusted accounts, and only from a comment that is
  nothing but a run record, so a marker quoted inside the ledger or any other text never counts.
  `Usage.from_result` sums tokens
  over every model in Claude Code's `modelUsage`, so subagents count.
- `vidhi.services.run_step` (`harness-step <step> <pr>`, command in `vidhi.cli.step`): picks the step's role, counts the round from trusted
  run records, stops a fix loop past 2 rounds unless the owner posted `/fix` (label `ai:stuck`),
  runs `claude -p` with `HARNESS_ROLE`, the step's model (`Project.model_for`: its `[models]` line,
  else `[project] model`) and the cap, and posts the run record. A clean
  test review with no open blocking `T` finding records the freeze point. It takes a
  `PrContext` (project, GitHub client, approvers, trusted accounts) and a `ClaudeRun` (the Claude
  runner, rules folder, checkout, plugin folder and place); the review, the test guard's
  `check_pr` and the ledger commands take the same `PrContext`. The run's environment comes from
  `vidhi.services.team_env` (`team_env`: two empty folders for the GitHub CLI and home, the
  minimal environment for the role, the step's model on every subagent).
- `vidhi.services.interactive_step` (`harness-step issue [--short] "<rough line>"`, spec 025): the
  one step that takes a line (`LINE_STEPS` in `vidhi.core.steps`) and talks to the owner. It first
  checks, all at once, a non-empty line, a terminal on input and output, no `GITHUB_ACTIONS`, the
  settings and the agent App's token (minted from the owner's key as for any local run); any
  problem stops it with exit code 2 before Claude Code starts. Then it opens Claude Code in the
  owner's terminal through `vidhi.adapters.claude_interactive` (`claude "/vidhi:issue <line>"
  --model <model>`, no `-p`, output not captured) in the same `team_env` as the product owner.
  The plugin's hooks apply as in every step. No gates. When Claude Code ends, the issues the team
  (a `[bot]` author) opened since the start get a run record, posted with the team's token; who ran
  comes from the owner's own sign-in. An interactive session reports no usage, so the record says
  `usage=unknown`. With no such issue nothing is posted and the terminal says so; a failed post is
  a warning and never changes the exit code. Issues are found by opening time on this computer's
  clock, so a badly wrong clock can miss them. Claude Code keeps its own session
  transcript in the owner's Claude folder; the harness keeps none for this step.
- Eval data (spec 002 AC43, AC44): `harness-step` runs Claude with `--output-format stream-json
  --verbose`, so its output is every message of the run, one JSON object per line; the last
  `result` message gives the outcome and tokens. The record adds `provider`, `models` (the
  `modelUsage` keys, sorted), `command` (the exact words, `shlex.join`, except that the value of `--settings` and `--plugin-dir` keeps only its last part, so no folder that can name a person is posted) and `prompt`, `started`
  and `ended` (UTC, to the second) and `transcript`. `models`, `command`, `prompt` and
  `transcript` are percent-encoded, so a model name from Claude's output cannot add a field such
  as `freeze=` or end the comment early.
- Model per step (spec 008): the record also carries `model` (the model the harness asked for,
  percent-encoded) and `model_from` (`step` or `project`); records written before have neither.
  The run's environment sets `CLAUDE_CODE_SUBAGENT_MODEL` to the step's model and
  `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1`, so every subagent the step starts runs on it (Claude Code
  2.1.257 or later); the plugin's agent files name no model. Claude Code does not check `--model`
  at start, so a refused model shows as an error result with no model usage and a refusal message
  (`claude_cli.model_refused`); `harness-step` then names the step, the model and its setting. A
  model blocked by an organization's `availableModels` at start is replaced with a warning and is
  not caught; the record's `models` field shows what really ran. A result with `is_error: true` is
  recorded as `error` even when its subtype is `success`.
- The provider is read from the model ids the run used, because the harness cannot see every
  place it can be chosen (environment, Claude Code settings files, a gateway): `bedrock` for ids
  holding `anthropic.claude` or Bedrock ARNs, `vertex` for `claude-...@version`, `anthropic`
  for plain `claude-...`, and `unknown` for anything else or a mix. The shapes are inferred from
  published examples, not from a specification. The harness passes no provider choice or cloud
  credentials into a run (Bedrock wiring waits for issue #8), but Claude Code settings in the
  person's home folder could still choose one, with credentials in `~/.aws` or gcloud's folder
  (the same `HOME` limit as SSH keys, above).
- `vidhi.adapters.transcripts`: the whole output is masked (secret formats plus the run's own tokens by
  value) and saved, before the result is read so a run with no result message keeps it too, as
  `<project>-pr<N>-<step>-r<round>-<started>.jsonl` in `VIDHI_TRANSCRIPTS_DIR`, or
  `~/.vidhi/transcripts` when unset, outside every repository. A new folder is created 0700 (a
  folder the person chose keeps its mode) and the file 0600 (on Windows the profile's
  permissions apply). A name that is not a plain file name is
  refused. The record says `transcript=local:<file>`, or `transcript=missing` when the file could
  not be written (the record is still posted, and the error goes to stderr). A transcript is
  never posted on GitHub. Known limits: nothing deletes old transcripts, so "at least 90 days"
  holds until the person deletes them, and the pointer names the file, not the machine; a
  review on GitHub keeps its transcript as a run artifact for 90 days in a private repository
  only (`artifact:<file>`; `not-kept:public-repository` otherwise, spec 004 AC18, see "Review on
  GitHub"); masking is line-blind, so a private key block with no end line masks the rest of the
  transcript.
- `vidhi.services.owner_commands` (`harness-ledger show|add|move <pr>`, command in `vidhi.cli.ledger`): the only way agents change the ledger.
  `add` takes the round from run records, stops on a repeated resolved finding and runs the
  evidence check; `move` to `upheld`/`dismissed` needs no role and a token that signs in as one of
  the approvers (`GET /user`), and `move` runs the regression check before resolving a bug.
  `commands` applies the approvers' `block R3` comments (port PR 6, below).
- `vidhi.adapters.git`: the one way the harness reads diffs (loop stops, changed lines, secret scan).
  Commits are resolved first (`--end-of-options`), the format is fixed whatever the person's git
  settings (prefixes, colour, external tools, `core.quotePath=false`, no context and no merging
  of nearby hunks, `--inter-hunk-context=0`), every file is read as text (`--text`, so a `-diff`
  attribute or a NUL byte cannot hide its lines), quoted names are decoded,
  and file headers are read only before a file's first hunk, so a content line such as `+++`
  is never mistaken for one. Non-UTF-8 bytes are replaced, not fatal.
  `run_git` (every other git question) decodes UTF-8 whatever the computer's code page and keeps
  other bytes (`surrogateescape`), so file contents compare and copy byte for byte, line endings
  included. Commands that print file names escape characters the console cannot show.
- Program text: every other adapter that starts a program (`claude_cli` for Claude Code,
  `github_cli` for gh, `launcher` for uv, `processes` for the project's own commands) passes
  `encoding="utf-8", errors="replace"`, so Windows never reads with its code page and a byte that
  is not valid UTF-8 becomes U+FFFD instead of stopping a step. The gh body on standard input is
  UTF-8 the same way. `claude_cli._text` decodes the bytes a timed-out run leaves the same way. A
  test scans `src/vidhi/` and fails on any call that asks for text mode without naming both.
- `vidhi.adapters.github_rest`: the one REST client (see "Third-party libraries").
- `harness-test-guard --pr N --base SHA` (CI): guards only PRs labelled `owner:ai`; a protected
  path change needs an approver's `/allow-protected-change`; the freeze point comes from trusted run
  records, and only from a clean `review-tests` or `bug-check` record; `/allow-test-change` and
  `/allow-protected-change` count only as the first word of an approver's own comment. Changes are
  read from where the PR left its base (`base...head`). The base, head and freeze point are
  resolved as commits first, so a freeze that is not a commit fails with a clear message; file
  names are read with `-z`, so a quote, tab or newline in a name cannot hide a change. A frozen
  test file that equals what `git merge-tree` makes of the freeze point and the merged part of the
  default branch (tests appended at the end allowed) does not count as changed; a file git reports
  as conflicting is compared with the freeze point only.
- `harness-test-guard rerun --pr N --comment ID --action A` (CI, the pipeline's `rerun-guard` job):
  `vidhi.services.test_guard.rerun_for_comment`. Only a `created` comment on an open PR whose first
  word is `/allow-test-change` or `/allow-protected-change`, written by an approver themselves
  (`is_approver_comment`), counts. It finds the newest run of the project's `vidhi-test-guard.yml`
  on the PR's head commit (`PipelineClient.latest_run`, newest first by `head_sha`; a 404 is no
  run) and re-runs it (`POST .../actions/runs/{id}/rerun`), a new attempt of the same
  `pull_request` run, so the check lands on that commit and reads the new comment. No run, a run
  not yet `completed`, or a refusal posts one PR comment saying what to do (press Re-run or push)
  and exits 0. With no run and no `vidhi-test-guard.yml` at the head commit, the comment only says
  the permission is recorded. Two tokens: the agent App's (`GH_TOKEN`) reads the PR and comment and posts; the
  workflow's own (`VIDHI_DISPATCH_TOKEN`, `actions: write`) asks for the re-run.
- The guard blocks a command that sets, unsets or clears `HARNESS_ROLE` (`HARNESS_ROLE=`, `unset`,
  `env -u`, `env -i`), read after removing quotes and backslashes; naming it (`grep`, `echo`) is
  fine. It also blocks setting, unsetting or clearing the variables that keep stored sign-ins
  out of a run (`GH_CONFIG_DIR`, `GH_TOKEN`, `GITHUB_TOKEN`, the enterprise tokens, any
  `GIT_CONFIG*`, `GIT_SSH`, `GIT_SSH_COMMAND`, including `+=`) and any command naming a git
  `credential.helper` or `core.sshCommand` setting; this check runs last,
  so a command that also merges gets the owner-only reason. Both checks are best effort: a
  command written another way (for example a script file the agent wrote and then runs) can get
  past them, and a command that only reads one of these names in a write-like form (for example
  `grep "GITHUB_TOKEN=" .github`) is blocked too. The owner-only ledger moves also check that the token signs in as the owner, above,
  which catches a run that reached the owner's sign-in anyway, but only for those moves.
- Commands are namespaced: `harness-step` runs `claude -p "/vidhi:<step> <pr>"`.
- Harness version (spec 001 AC10): the record carries `vidhi=<version>` and `rules=<hash>` (the
  same hash `harness-rules show <role>` prints for the step's role), and `harness=<hash>` over the
  version, that rules hash, `.claude/settings.json`, `.harness/project.toml`, the step's model and
  the step's cap. `harness-step` refuses to start (exit 2) when it cannot find the generic rules.
- One preparation (plan `one-run-preparation`): only `run_step` and `interactive_step` start a
  team run, and both prepare it through `services/prepared_run`. A flow that decided the sign-in
  early (the review, the architecture review) passes it to `run_step` in `ClaudeRun.sign_in`, so
  Claude Code is asked once.
- Claude sign-in (spec 060 AC1 to AC8, ADR 0010): `core/claude_sign_in` owns the sign-in
  decisions. The words that show Claude refused a run are listed in `review` and
  `pipeline_refusal`. Each kind (`SUBSCRIPTION`, `API_KEY`) holds its variable, record words, billing line
  and refusal messages, and `SignIn.env_from` and `without_sign_in` say what a child process may
  get; other modules pass the object on. `choose` allows a
  subscription or an API key, never both. It reads `CLAUDE_CODE_OAUTH_TOKEN` and
  `ANTHROPIC_API_KEY` (empty counts as unset); on a computer (not `GITHUB_ACTIONS`) it also asks
  `claude auth status`, run in the team run's environment with neither variable, for a saved
  sign-in. With a key, only the answer `none` allows its use; `claude.ai` or `oauth_token` means
  both are there, and any other answer stops the run. With no variable at all, `claude.ai` or
  `oauth_token` is a subscription, `api_key` or `api_key_helper` (a key named in Claude Code's own
  settings) counts and is billed as a key, `none` or no answer stops the run, and any other answer
  runs without a `sign_in` in the record. `run_step`, the terminal interview, the GitHub review
  and the architecture review check this before they change anything, and so do the pipeline's
  `accept` and `claim`, `/walkthrough`, the interview and onboarding on GitHub. The steps of
  `step.yml` that run no Claude are given the word `set` for each secret that exists, never its
  value. `secret_problem` names what a workflow's secrets lack or have twice, for the settings
  checks, and `services/sign_in.key_conflict` is what `harness-doctor` asks. The run record
  holds `sign_in=subscription|api-key`, and a key run logs that it is billed before Claude starts.
  Claude gets only the variable in use; a test run (see "Test runs") gets neither, and both values are masked in output. `review.yml`, `step.yml` and `architecture.yml`
  take both as optional secrets.
- Minimal environment (spec 001 AC26, AC30): Claude gets only the basics that are present (`PATH`,
  `HOME`, `USER`, `SHELL`, temp and locale; on Windows `USERPROFILE`, `SYSTEMROOT`, `WINDIR`,
  `COMSPEC`, `PATHEXT`), `VIDHI_AGENT_TOKEN` passed on as `GH_TOKEN`, the one Claude sign-in variable in use (below),
  `VIDHI_AGENT_SLUG` and the variable named by `owner_variable` (so `harness-ledger` inside the
  run knows whom to trust; only a name ending in `OWNER` may be kept, anything else is refused), and
  `HARNESS_ROLE` set from the step. `GH_CONFIG_DIR` points at an empty temporary folder and
  git's credential helpers are switched off (`GIT_CONFIG_COUNT`, read after the person's config
  files, so the empty value also clears helpers set there; inferred from git's documentation, not
  yet tested against URL-specific helpers), so `gh` cannot use its stored sign-in and git uses no
  stored credential helper. Since port PR 6 every `harness-step` run also gets an empty home of
  its own (see "Run home", below), so git cannot reach SSH keys in `~/.ssh` or a `~/.netrc`.
  A command that undoes these settings is blocked best effort (see the guard,
  above), so on a person's own machine this is a strong default, not a guarantee. Never the owner's `GITHUB_TOKEN` (the harness's own client uses it to post the record),
  the agent key, `APPDATA` or any other variable. The CLI commands (`harness-step`,
  `harness-ledger`) read `GITHUB_TOKEN`, or `GH_TOKEN` when it is unset, so `harness-ledger` works
  inside a run with the agent's token. On the owner's machine `harness-step` mints the App token
  from its key (port PR 6, below); in Actions the job sets `VIDHI_AGENT_TOKEN`. Not yet run on
  Windows or macOS.
- Known limit: the agent and `harness-step` post as the same App, so an agent holding its token
  could post a comment that is a whole run record, or edit one the harness posted. The guard does not block `gh pr comment`. The
  owner's review of the run records and the freeze point remains the check; port PR 6 revisits
  this with the gates.
- `vidhi.core.secret_scan` (spec 001 AC27, AC28): `mask` replaces private key blocks and GitHub,
  Anthropic, AWS and Slack token formats (also glued to other text) and PGP key blocks with
  `[masked]`, plus exact values the caller passes; `GitHubClient` masks every comment it posts or
  edits, including its own token. Claude's error output is masked before it is shown, including
  the run's own `GH_TOKEN` and Claude token by value. `harness-secret-scan --base SHA [--head SHA]` reads the PR's added lines (fixed
  diff format, commits resolved first) and prints `file:line` and the kind of secret, never the
  value; exit 1 when anything is found. Every file is read as text, so a large binary file is
  read whole. Known limits: only these formats; a secret split across lines or encoded is not
  found.
- `test-guard.yml` (reusable, `workflow_call`): inputs `pr`, `approvers` (comma-separated logins) and
  `agent_slug`. It checks out the project with full history and vidhi at its stamped version into
  `$RUNNER_TEMP/vidhi`, then runs `harness-secret-scan` and `harness-test-guard --pr` from it with
  `uvx`. Event values reach the shell only through `env`. The stamped version is
  `v0.1.0`, which exists only from the release (port PR 8); a test keeps every stamped version
  equal to the package version.
- Trusted accounts: every approver (`vidhi.config.env.approvers`), `github-actions[bot]`,
  and the project's agent App as `<slug>[bot]`, with the slug from `VIDHI_AGENT_SLUG` (set from
  `create-github-app-token`'s `app-slug` output in Actions). No App name is fixed in code, so each
  project names its App freely; a value that is not a valid slug is refused. Only an approver's
  own `/fix` grants another fix round: an approver login never ends in `[bot]`. (Inferred, not checked
  against a documented grammar: GitHub App slugs are lower-case letters, digits and hyphens.)

## Gates, red check, walkthrough, App token and run home (port PR 6)

From vaikhari-ai PR 64 (gates, red check, walkthrough check), plus the approver list, the
`block R3` command, the local App token and the run's own home.

- Approvers (spec 001 AC13 to AC15): `vidhi.config.env.approvers` reads the variable `owner_variable`
  names as comma-separated logins (spaces trimmed, empty entries skipped; a `[bot]` login raises
  `ValueError`). Every command that used to compare with one owner login takes the approvers as a
  set: the gates, `/fix`, the test guard's `/allow-*`, the owner-only ledger moves, the metrics'
  and export's judgements. Several approvers work without a harness change.
  The workflows always send the list as `HARNESS_OWNER`. Each command a workflow starts calls
  `vidhi.config.env.take_workflow_approvers` first, which copies it under the project's
  `owner_variable` unless that one is already set.
- Gates (spec 002 AC8, AC12, AC24): `run_step` calls `gate_refusal` (`vidhi.services.gates`) before Claude runs. `tests`
  needs a comment whose whole first line is `/approve-spec` from an approver
  (`vidhi.core.spec_approval`, which the pipeline uses too); approvals from
  anyone else, the agent App included, are named as ignored in the refusal; with no approver
  named it says which variable to set. `implement` is refused while an open blocking `T` finding
  is in the ledger, and the refusal names it. Exit 1, nothing posted. `fix` is refused while a
  finding is disputed, then past the round cap without an approver's `/fix`. Each gate is a small
  function taking one `GateInput`; `GATES` lists them per step, in order, and the first refusal
  wins. The round cap runs last because it is the one gate that writes (the stuck label).
- What a spec approval was given for (spec 056 AC1, AC2): `services.spec_standing.note_spec_approval`
  posts one comment per approval with a `harness-spec-pin` marker (approval id, the PR's commit and
  its spec files). An approval that arrives while a `harness-step` runs gets the commit that step
  started from.
  `harness-pipeline accept` does it when the comment arrives, and the pipeline and `harness-step`
  before the next step, so an approval from an older version is noted for the spec of that moment. An
  approval of a spec PR that QA has not read yet is not noted. `spec_standing` compares the criteria
  of the specs the PR changed then or changes now, at the noted commit of the latest approval and at
  its head, so a change taken out of the PR is seen. A criterion is all the text up to the next one;
  only spaces and line breaks may differ. A difference stops the pipeline (`PrState.spec_changes`) and every
  `harness-step` on a PR except `spec-review` and `spec-answer` (`around_step.pass_gates`), with the
  old and new text.
- Questions only the owner can answer (spec 056 AC12): a reviewer sets `owner_decides` on a finding.
  While it is `open` (`Finding.asks_owner`), `Ledger.move` refuses every move, the pipeline stops
  before any other step, every step after the spec refuses (`services.ruling_gate`) and `ready`
  refuses. An upheld spec question gets one more `spec-answer` even after two tries.
  `/dismiss` and `/uphold` rule on it with no dispute, and the pipeline goes on when nothing waits for
  the owner any more (`Ledger.undecided`). The metrics do not count a dismissed one as an invalid
  finding.
- Approver commands: `vidhi.core.commands` lists every command once (`/approve-spec`,
  `/approve-design`, `/approve-plan`, `/revise-plan`, `/fix`, `/uphold`, `/dismiss`, `/root`, `/allow-test-change`,
  `/allow-protected-change`, `block`, `valid`, `invalid`) with what it does. The gates, the ledger,
  the test guard and the export take the spelling from it, and the tool guard's pattern is built
  from it, so a command added there is blocked for every role. Each reader keeps its own matching
  rule today (whole first line for `/approve-spec`, first word for `/run-next` and `/revise-plan`,
  whose answers may follow on the same line, first word for `/allow-*`, whole comment for
  `/fix`, command then ids for the rest).
- Labels: `vidhi.core.constants` holds `owner:ai`, `owner:human`, `ai:stuck`, `ai:disputed`,
  `ai:ready-to-merge` and `screens`; no module spells a label itself.
- `block R3` (spec 002 AC42): `harness-ledger commands <pr>` (`apply_owner_commands`), and
  `harness-step` before its gates on every PR step. A comment starting `block <id>` from an
  approver makes the finding blocking (`Ledger.make_blocking`, the note says `Made blocking by the
  owner (<login>)`); from anyone else it gets a reply and changes nothing. Resolved, dismissed and
  deferred findings are refused ("raise a new finding instead"; deferred is refused too because a
  deferred finding may not block); an unknown id lists the open ids. Each reply carries
  `<!-- harness-command v1 project=<id> comment=<comment id> -->`, and a command with a trusted
  reply is never applied again; a reply from anyone else does not count. The ledger is saved
  before the replies are posted, so a failed save leaves every command unanswered.
- Root step per finding (spec 038, plan 038): a finding has `root_step` (`spec`, `design`, `plan`,
  `tests`, `code` or `unknown`), `root_line` and `root_set_by` (`reviewer` or `approver`). The root
  step is the earliest one that could have prevented the finding. A new finding that says `spec` or
  `plan` names a line in `specs/` or `docs/plans/`, or is itself about one, else it is saved as
  `unknown` (`vidhi.core.root_line`); findings already saved and `/root` need no line. The reviewer writes
  `root_step` in the JSON given to `harness-ledger add`; a missing or unlisted value is saved as
  `unknown`, and `add` always saves `reviewer` as who set it. A finding saved before this reads as
  unknown. An approver's `/root <id> <step>` (`vidhi.core.root_steps.parse_root`) is applied by
  `apply_owner_commands` like `block` and the rulings: answered once, the latest on a finding
  wins, anyone but an approver writing themselves changes nothing, a wrong id or step changes
  nothing and the reply lists the ids and steps (`vidhi.services.root_commands`). `Ledger.set_root`
  changes only those fields, in any status. The weekly metrics have a column per step,
  `findings_root_<step>`, without dismissed findings (`vidhi.services.metrics_roots`); the export
  writes both fields as part of the finding.
- Question counts (spec 039, plan 039): the issue step and the spec step (through `harness-questions`) comment a hidden
  `<!-- harness-questions v1 project=<id> step=issue|spec count=<n> -->` on the issue
  (`vidhi.core.question_counts`). The metrics source reads the comments of the issue a PR belongs
  to (see "Closing lines" below); the weekly file sums each step's lines into `questions_issue`
  and `questions_spec` (`vidhi.services.metrics_questions`), only from trusted accounts and only
  for a count of zero or more. No line is an empty column, never 0. The export has a `questions`
  line per PR, issue and step.
- Rulings on disputes by comment (spec 006, plan 006): see "Rulings on disputes by comment" below.
- AC coverage check (spec 007, plan 007): `harness-ac-coverage`. After a clean `tests` step,
  `harness-step` runs it before the red check and posts its result on the PR; a gap fails the step
  and the new tests are then shown but not judged. `test-guard.yml` runs it on every push
  (`--pr N --base SHA`, even after an earlier step failed), once the PR has a `Scenarios:` commit or
  a trusted run record for the tests step; before that it passes, saying nothing is checked yet.
  The spec is the one `specs/NNN-*.md` file the PR adds (else changes). Its criteria are the
  `- **ACn** text` bullets under its "Acceptance criteria" heading; a criterion containing
  `Not testable by a scenario: <reason>` is listed as excluded. A scenario belongs to the spec when
  it, its Rule or its Feature carries `@spec-NNN` (read as a number); only `@ACn` tags on the
  scenario or its Examples count, and a tag that looks like one but is not exact (`@ac3`) is named
  as wrong. Only `.feature` files git tracks under `[paths] tests` are read. It runs `git diff`,
  `git log` and `git ls-files` and writes nothing. Reading the feature files is
  `vidhi.core.feature_tags`; the comparison `vidhi.core.ac_coverage`; git and the PR
  `vidhi.services.ac_coverage`.
  Exclusion flag (spec 016, plan 016): `approved_criteria` reads the spec at the PR's base commit
  (`git cat-file -e` then `git show`; None when the PR adds the spec). An exclusion the base did
  not have, or whose reason differs, is marked `new in this PR` or `changed in this PR, was: <old>`
  in the coverage list and in a failure message. Only the parsed exclusions are compared, never
  prose, and a flag never changes pass or fail. A run by hand (`--spec`) has no base and no flags.
- Spec check (spec 017, plan 017): `harness-spec-check`. The product owner runs `--spec <file>`
  before opening a spec PR; `test-guard.yml` runs `--base SHA` on every push, even after an
  earlier step failed. It reports, all at once and as `file:line: what. fix.`, a missing required
  section, criteria not numbered 1, 2, 3, a line that looks like a criterion but is not
  `- **ACn** text`, a criterion not ending with its source in brackets, no filled
  `- **Plan review:**` line, open-decision words (`decision needed`, `open question`,
  `to be decided`, `TBD`, `TODO`) and em dashes. In CI it reads every `specs/NNN-*.md` the PR adds
  or modifies; a spec that exists at the base counts only problems its base version did not have,
  matched by kind and criterion or text, not by line. It also reads the table under `## Proof`
  (`vidhi.core.proof_table`): a criterion with no row, an empty cell, or a row for a criterion the
  spec does not have. The table is checked in a spec that is not on the default branch yet or that
  has a table there. In CI the PR's base is compared; by hand `origin/HEAD`, and a checkout without
  that ref counts the spec as new. Exit 0 passed or nothing to check, 1
  problems, 2 a file or commit that cannot be read. The rules are `vidhi.core.spec_check` (it
  reuses the coverage check's criterion patterns); git is `vidhi.services.spec_check`.
- Red check (spec 002 AC10): `vidhi.services.red_check`, run by `harness-step` after a clean `tests` step
  in the current checkout. Each test file added or changed since the PR's base (`PullRequest
  .base_sha`) that has a test's name runs once with its kind of test (`core.test_files`: the first
  `[[runners]]` entry whose `prefix` holds it and whose `files` match; a test name in no folder
  fails). `core.runners` reads a kind and `core.test_verdict` judges the JUnit report for it: a
  failure is expected when its type or message starts with one of the kind's marks, and an error
  only when `errors_expected` is set. Skips, passes, a report with no test and no report fail. The
  report's place is `{junit}` in `junit` or in an `env` value. The proof of a fix
  (`core.fix_proof`) uses the same reading: an expected failure before, a pass after. Tests that a changed file had at base (listed
  from a `git worktree` of base) are not judged. The tests run as "Test runs" says, with no keys. Problems are posted on the PR and fail the step.
- Early check (spec 070): in the `tests` step the engineer runs `harness-new-tests check <pr>`, which
  calls the same `services.new_tests.judge_new_tests` as the check after the step and posts nothing.
  It runs no test while work is not committed (`adapters.git.uncommitted_files`, `.harness/` left
  out). `RedResult.not_judged` names the lines that are no fault of a test (containers, install,
  settings, a missing report, a time or memory limit; a limit one test file reached is marked). It
  exits 0 when clean, 1 with things to fix, 2 when something was not judged. In the team's container
  it runs outside through the proxy, with the commits; `cli.box_client` looks for uncommitted work
  first. After the step, red lines are posted also when coverage fails, under their own heading.
- Size of the check after a fix (spec 072): before a review or QA starts, `services.check_scope.notice_for`
  reads the run records and the findings list and `core.check_scope.scope_of` decides. The check is
  scoped when the latest fix runs since this step's last ok run answered findings (the run record's
  `answered=` field, written for the `fix` step from the findings waiting when it started), none of
  them blocks now, the step ran ok before at another commit, and the code was not built again. In
  any other case it is full, with the reason as the line the report starts with, or nothing for the
  first check of a build. `fix_loop.step_prompt` adds the notice after the owner's `/fix` words;
  the review and QA skills say how to read and what to mark as carried over. Nothing checks that
  the report starts with the line.
- Early explanation check (spec 072): `harness-explanations check <pr>` calls
  `services.explanations.unexplained_in_checkout`, the same function the comment after the push
  uses, and posts nothing. Like the early check of the tests, it refuses work not committed
  (`core.box_commands.EARLY_CHECKS`) and runs outside the container with the commits. Exit 0 clean,
  1 with places named, 2 when it could not judge. The `implement` and `fix` skills tell the engineer
  to run it before the push.
- Red output (spec 049): `services.new_tests.show_red_output` keeps one comment per PR
  (`harness-red-output`, written again by `services.one_comment`) with the failing output of the new
  tests. It is written after `tests`, after a `triage` that pushed before the code was built, and
  before `bug-check` when the checkout is on the PR's commit. `core.red_output` masks secrets, breaks
  hidden harness lines and cuts long text.
- Explanations (spec 049, spec 056): `core.explanations` finds Python functions, methods and classes
  with no docstring (`@overload` forms are skipped) among those whose own lines are new or changed
  against where the PR left its base. Own lines leave out nested definitions, so a class does not change when one
  method does. After `tests`, `triage`, `implement` and `fix` the checkout is read and only
  reported. Before `review-tests`, `bug-check` and `review` the PR is read through the API: by hand
  the step is refused, and in the pipeline `explain_first` sends `triage`, which uses no fix round.
  When the last triage already started with something unexplained, the owner is asked. One comment
  (`harness-explanations`) names each place, and code files in other languages as not checked.
- Test disputes (spec 056): the engineer runs `harness-test-dispute <pr>` with a JSON list
  (`vidhi.services.test_dispute`, `core.test_dispute`), which posts one comment with a hidden
  `harness-test-dispute` line. `dispute_standing` reads it with the run records and the approvers'
  `/allow-test-change` and `/run-next` comments on the PR. While any dispute is unanswered the
  pipeline stops and names all their tests. `/allow-test-change` allows them all, `/run-next` turns
  them all down, and either way the step that raised the dispute runs again; a fix round used by an
  allowed one is given back. The permission covers the allowed files; a comment with no dispute
  before it covers every frozen test, and so does `/allow-test-change all` at any time. The
  pipeline's `accept` job takes `/allow-test-change`, and ignores it when no dispute waits for it.
- Update step (spec 056): when the code review is next and GitHub says the PR cannot be merged
  (`services.update_branch.conflicts`; an unknown answer is asked three times, then means yes it
  can), the pipeline runs `update`. `run_step` starts the merge of the base branch with no commit,
  refusing uncommitted or untracked files, another commit than the PR's head, and conflicts in protected or
  secret paths. The conflicting files are put in `VIDHI_CONFLICTS`, which lets the guard add them to
  what the engineer may write for that run. Afterwards the merge must be committed, pushed and free
  of conflict marks; anything not pushed is undone with a hard reset to the commit before, also when
  Claude is cut off, and never on another branch than the one the merge started on. A dispute raised
  here is followed by a `fix` once allowed.
- Page status (spec 049): `services.page_status`, called by `run_step` in place of Claude, after the
  gate that review and QA are clean. `core.page_status` picks the rows; `adapters.github_files` writes
  one commit through GitHub's git data API on top of the PR's head, never forced. A row that also
  names another spec changes only when a built row, and no planned one, is about that spec alone.
  What cannot be changed is named in one comment. The run record has the role `harness`.
- Walkthrough on request (spec 054): an approver's `/walkthrough` comment is read by
  `read_trigger` and decided by `vidhi.services.ask_walkthrough`. It refuses, with one reply, a
  comment that is not an approver's, a switched-off pipeline, an issue, a closed PR and a PR the
  team did not build. In `step.yml` the job `walkthrough` runs `harness-pipeline walkthrough` on
  the PR's latest commit, in the pipeline's own concurrency group, with read-only contents. The
  command first puts the default branch's `.harness/`, `.claude/` and workflows over the PR's. The
  job claims no feature, changes no label and starts no run. `walkthrough-cleanup` says on the PR
  that a failed or cancelled run did not finish. The pipeline leaves walkthrough run records out
  when it chooses the next move, and the gates do not apply to the step.
- Every headless team run passes `--strict-mcp-config`, so no `.mcp.json` in a checkout starts a
  server.
- Old walkthrough check: `harness-walkthrough-check --pr N` and the reusable `walkthrough.yml` stay
  for projects that still require `harness/walkthrough`; the status is now always `success`. The
  project template has no caller, setup asks for no such check, and `doctor` adds a note (never a
  problem) when the caller file or the required check is still there.
- App token (ADR 0001 section 6, spec 001 AC26): `vidhi.adapters.app_token` reads the key file named by
  `VIDHI_AGENT_KEY_FILE` and the App ID in `VIDHI_AGENT_APP_ID`, signs an RS256 JWT (iat 60 s
  back, exp 9 minutes ahead), finds the installation (`GET /repos/{repo}/installation`), reads the
  App's slug (`GET /app`) and asks for an installation token limited to the project's repository.
  `harness-step` adds it as `VIDHI_AGENT_TOKEN` (and the slug, unless one is set) before
  `minimal_env`; nothing is minted when `VIDHI_AGENT_TOKEN` is already set (Actions). Errors name
  the variable to fix and never the key. Records and replies that `harness-step` itself posts
  still use `GITHUB_TOKEN` (the owner's) when it is set.
- Run home (spec 001 AC26): `harness-step` makes one temporary folder per run, removed after it,
  with an empty GitHub CLI config and an empty home. `HOME` and `USERPROFILE` point at the home;
  `CLAUDE_CONFIG_DIR` keeps Claude Code's folder (the owner's `~/.claude`, where the vidhi plugin is
  installed); git commits as `<slug>[bot]` (`GIT_AUTHOR_*`, `GIT_COMMITTER_*`); after the reset of
  stored helpers, one credential helper answers with `$GH_TOKEN` when git asks (the token is in no
  git setting), and `git@github.com:` and `ssh://git@github.com/` are rewritten to HTTPS. Known
  limits: tools that keep caches or settings in the home (uv, npm, pnpm) start cold in every run
  and download again; `.claude.json` placement with `CLAUDE_CONFIG_DIR` is inferred from Claude
  Code's documentation, not yet checked in a real run; not yet run on Windows.


## Rulings on disputes by comment (spec 006)

- `vidhi.core.ledger.parse_ruling` reads a comment whose first words are `/uphold` or `/dismiss`, then
  finding ids separated by spaces or commas (a repeat counts once); the rest, without a leading
  `:` or `-`, is the reason. `Ledger.rule` accepts only a `disputed` finding and moves it through
  `Ledger.move`, so `history` records the dispute and the metrics and export see `upheld` or
  `dismissed`; the note gains `Upheld by the owner (<login>)` with `: <reason>` when there is one.
  Any other status is refused with the status and a pointer to a new issue.
- `apply_owner_commands` handles rulings with `block R3`, oldest comment first, in the same pass
  that `harness-step` runs before its gates and `harness-ledger commands <pr>` runs on demand.
  Only an approver writing themselves counts (`vidhi.core.owner`). One reply per comment, one line per
  id, with the same `harness-command` marker; answered comments are never read again, so an edit
  after the reply changes nothing. For each id only the newest waiting approver ruling applies;
  older ones get a line naming the comment that replaced them. A ledger that cannot be read, or a
  save GitHub refuses, applies and answers nothing and fails the step ("Owner commands not
  applied"). GitHub refusing the token (401 or 403) while reading is raised instead, so the caller
  names it as it does for every other call with that token.
- The review on GitHub applies them itself before it remembers the ledger, and tells `run_step`
  not to apply them again (`commands=False`); see "Review on GitHub (spec 004)" below (spec 022).
- `sync_disputed_label` keeps `ai:disputed` in step with the ledger after every apply and every
  `harness-ledger move`; a refused label change is printed and retried at the next run.
- Ready check: `harness-ledger ready <pr> [--label]` (`mark_ready`) refuses, naming the open
  disputes, while any finding is disputed; otherwise it marks a draft ready
  (`GitHubClient.mark_ready`, the GraphQL mutation `markPullRequestReadyForReview`, because REST
  cannot change a draft) and with `--label` adds `ai:ready-to-merge`. The guard sends every role
  there: `gh pr ready` (not `--undo`), that mutation through `gh api`, and any gh command that
  adds `ai:ready-to-merge` are blocked. Best effort like every shell check; the owner's own
  session is not guarded, and `/vidhi:run` uses the same command.
- Fix gate: `_gate_refusal` refuses `fix` while any finding is disputed, so all upheld findings
  are fixed in one round once the owner has ruled on every dispute.

## Plugin, hooks, launcher, rules and doctor (port PR 7)

**Plugin.** The repository root is the marketplace and the plugin (`.claude-plugin/`,
`agents/`, `skills/`, `hooks/hooks.json`, `rules/`, `templates/`, `project-template/`).
`claude plugin validate .` passes, with one warning: no icon. Agents and skills are the v1 files
from vaikhari-ai PR 65, generalised: commands are `/vidhi:<step>`, one skill per `harness-step`
step plus `run`, and all set `disable-model-invocation: true`. Every step skill's first command is
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show <role> --step`: it prints the rules and,
in the same call, exits 1 unless `HARNESS_ROLE` is that role, so a step started without
`harness-step` stops even if the hook did not fire (spec 001 AC29). The owner's `/vidhi:run`
starts each step through `harness-step`.

**Hooks**, all in exec form (no shell, so Windows needs no Git Bash):

| Event | Command | What it does |
|---|---|---|
| SessionStart | `uvx --from ${CLAUDE_PLUGIN_ROOT} harness-hook`, timeout 600 s | installs the launcher if needed (every session), then prints `rules/always-on.md` (with the project's replace or extra) as context when a role is set (AC9); with no role, in a project with `.harness/project.toml`, it prints `rules/hand-run.md` instead and never blocks |
| UserPromptExpansion | the launcher, `onFailure: block` | a `vidhi:` step without a role is refused with the `harness-step` command to use; `vidhi:run` with a role is refused; other plugins' commands pass |
| PreToolUse | the launcher, `onFailure: block` | the guard, as before |

`harness-hook` reads `hook_event_name` from the event and dispatches; an event with no name is a
tool call. Without a role, unreadable input is allowed (a person's own session is never limited);
with a role it blocks.

**The guard's sign.** `team_env` names a file in the run's temporary folder (`VIDHI_GUARD_SIGN`). The
hook creates it on every UserPromptExpansion and PreToolUse of a team run, so already when Claude Code
reads the step's own command. After the run, `run_step` and `interactive_step` ask
`vidhi.services.guard_sign` for it. Without it the run is recorded with `outcome=error`, its result is
not looked at, and the first line of the message says that the guard did not start. SessionStart leaves
no sign, because that hook runs through `uvx` before the guard is installed.

**Launcher** (`vidhi.adapters.launcher`, owner decision 2026-12-14). Through `uvx`, a cached hook call
takes about 0.67 s on Windows (4.34 s the first time; the owner's measurement, 2026-12-07) and
0.06 s on Linux. The SessionStart hook installs vidhi once per version into
`${CLAUDE_PLUGIN_DATA}/venv-X.Y.Z` with `uv venv` and `uv pip install <plugin root>`, and the other
hooks call `venv-X.Y.Z/Scripts/harness-hook.exe` directly: on Windows that is the real entry
point; on Linux and macOS a relative link there points at `bin/harness-hook`, so one path in
hooks.json works on every OS. A guard call through it took 0.09 s on Linux. A done mark is written
last and holds a fingerprint of the plugin's Python files; a venv without it, or with the fingerprint
of other files, is removed and rebuilt. So a checkout of vidhi-ai whose code changed gets a new guard
at the next session start; a session that is open during that rebuild has its calls blocked for those
seconds. `[tool.uv] cache-keys` in `pyproject.toml` does the same for the commands started with
`uvx --from <plugin folder>`, which otherwise keep running the old code of the same version. A lock file created with `O_EXCL` keeps two
sessions from installing together; a lock older than ten minutes is taken over. The venv is built
in place, never moved, because its scripts name its Python by absolute path. The version in the
hooks.json path is stamped like the workflows' (port PR 8 checks it).

Known limits: not yet run on Windows. If the install fails (no `uv` on PATH, no network), the
SessionStart hook reports why, and every later tool call is blocked by `onFailure: block` until it
is fixed, in the owner's own sessions too. `onFailure` needs Claude Code 2.1.295 or later.

**Owner commands** (`vidhi.core.owner`). An approver's command counts only from their login and
without Claude Code's footer ("Generated by" or "Generated with" `[Claude Code]`), because in an
approver's own session Claude posts under that login. Used by the spec gate, `/fix` rounds, the
test guard's permissions, `block R3`, metrics and the export; a refusal says whether a comment
was "posted by Claude" or "not an approver". The guard's `OWNER_COMMAND` blocks any role command
that contains `/approve-spec`, `/approve-design`, `/approve-plan`, `/revise-plan`, `/uphold`, `/dismiss`, `/fix`, `/allow-...`,
`valid R3`, `invalid R3` or `block R3` (every other id too). Known gap: a role can write such text
into a file with the Write tool and post the file; with team runs posting as the agent App, such a
comment still never counts.

**Rules.** `rules/always-on.md`; `rules/hand-run.md` for a session run by hand; `core/` writing, readable-code (vidhi-ai `CLAUDE.md` rule 9, for
every stack), architecture (layers, ADR 0006), code-style, testing, review, delivery, adr-and-design, security, data; `roles/<role>.md`;
`stack/python.md` and `stack/typescript-react.md`, generalised from the Vaikhari conventions;
`stack/typescript.md`, `stack/vue.md` and `stack/nestjs.md` (issue 213), each loaded on its own, with
`vue` and `nestjs` listed beside `typescript` in a project's `[rules] stack`. The
wheel bundles `rules/` as `vidhi/_rules`, so `harness-rules` finds them in a skill's Bash call,
where `CLAUDE_PLUGIN_ROOT` may be unset.

**harness-doctor** (`vidhi.cli.doctor`, `vidhi.services.doctor`, spec 001 AC3, AC4, AC7). In the project root: invalid settings
are reported alone; otherwise every problem is listed at once: no `vidhi_version`, a doctor of
another version, the plugin pin in `.claude/settings.json` missing or at another ref, each workflow
whose `uses: rsoman/vidhi-ai/...@ref` differs (named with the ref found), and rule conflicts for
every role and the always-on rules. In a project whose workflows call the harness it also names
what would stop the team's container: no `[tests] image`, also with no kind of test (a kind with no
image at all is already named by the image check), and one name with different fixed values in two
kinds. It notes, without failing, an empty `[network] allowed` and a kind of test whose image is not the
default one, since the team's commands run in the default only. The plugin pin is not asked of vidhi-ai's own repository
(`repository = "rsoman/vidhi-ai"`), since the code under run is the plugin there. vidhi-ai's own
`.harness/project.toml` has one test runner, for `tests/`, so the tests step can run a new test
file there. Exit 1 with the
problems on stderr, else 0 with a summary.
`test-guard.yml` runs it first.

**Project template.** `.claude/settings.json` (marketplace `vidhi` from `rsoman/vidhi-ai` at
`v0.1.0`, `vidhi@vidhi` enabled), `.harness/project.toml`, `.harness/rules/README.md`, the caller
`vidhi-test-guard.yml`, and the issue forms (with the interview's
`decisions` and `open_decisions` fields, spec 005). `tests/test_team_files.py`
checks it loads and that `harness-rules show` works for every role on it.

## Release (port PR 8)

`vidhi.release` keeps one version everywhere (spec 001 AC18, ADR 0001 section 7). The version is
stamped as a literal in `pyproject.toml`, `.claude-plugin/plugin.json`, the launcher path in
`hooks/hooks.json`, every `ref: vX.Y.Z` in `.github/workflows/`, and the project template's
`vidhi_version`, plugin ref and `@vX.Y.Z` callers. `python -m vidhi.release check` prints the one
version or lists every place with its version and exits 1; `bump X.Y.Z` rewrites them all (then
run `uv lock`); `notes X.Y.Z` prints that version's `CHANGELOG.md` section and fails if there is
none. `tests/test_release.py` checks the repository agrees with itself.

`release.yml` runs on every push to `main`: it reads the version with `check`, and if the tag
`vX.Y.Z` does not exist yet, creates it on the pushed commit with `gh release create`, using the
changelog section as the notes. Otherwise it does nothing. So merging a release PR (a bump plus a
changelog section) releases, and nothing else does. It uses `GITHUB_TOKEN` with `contents: write`;
a tag made with that token starts no other workflow.

## Move to another version (spec 013)

`harness-move [X.Y.Z]` (`vidhi.cli.move`, plan 013); the target defaults to the running version.
It refuses inside a team run and outside a project (no `.harness/project.toml`). Released versions
and their notes come from `gh api repos/rsoman/vidhi-ai/releases`; drafts and pre-releases do not
count. `vidhi.core.version_places` finds `vidhi_version`, the plugin `ref` (not asked of vidhi-ai)
and every `uses: rsoman/vidhi-ai/...@ref` line that is not a comment, as positions in the text, so
only the version changes and line endings stay. Every file is read, parsed and checked for write
access before the question; if a write fails, the files already written are put back.
`vidhi.core.release_notes` picks each **Breaking** change, the `Upgrade` section and each
`Upgrade:` paragraph of the versions passed, and shows notes with none of these whole. After
writing, the health check of the target runs: in-process when it is the running version, else
`uvx ... harness-doctor` at its tag. Exit 0 moved, declined or nothing to do; 1 a failed health
check or write; 2 refused before writing.

## Setup command and GitHub check (spec 003)

**harness-init** (`vidhi.cli.setup`, plan 003). Run with `uvx --from git+...@vX.Y.Z harness-init`
in the project folder, or `vidhi harness-init` through the shell function the setup guide's step 1
adds (it runs `uvx` at the tag in the user variable `VIDHI_VERSION`; no harness code involved). It refuses when `HARNESS_ROLE` is set (a team run's `gh` calls would get past
the guard's path checks) and outside a git repository; it works from the top folder that
`git rev-parse --show-toplevel` names. Every answer is gathered first, from flags or questions, so
`--no-input` stops before writing when one is missing (a found default counts as an answer and is
printed). Then it prints the one-version-per-computer note, lists each template file as `add`,
`merge into` or `keep`, prints each merged file whole, asks, writes, and runs
`doctor.check_project`. With the images it offers the package sites (`core.package_sites`) of the
project's languages (the npm registry also for any `package.json` or `tsconfig.json`) that
`[network] allowed` does not list, and writes them on a yes, or names them
to add by hand when the list cannot be rewritten (such as one over several lines). It says the
image note in a project with Python and JavaScript, or with such another image. Saying no to the files writes and checks nothing and goes on to the GitHub
settings, when `.harness/project.toml` is there and readable (else it stops and says so), and it warns when the
test guard's workflow is missing, because the branch rules require its check. Exit 0 done or
declined, 1 a failed health check or a refused GitHub change, 2 usage or a missing answer.

**Files** (`vidhi.services.setup_files`; the byte-keeping JSON edits are `vidhi.core.json_text`). Defaults: the repository from the `origin` remote (https, `git@`,
`ssh://`); the stack from markers at the top folder and one level down (`pyproject.toml`,
`setup.py`, `setup.cfg`, `Pipfile`, `requirements*.txt`; `package.json` with `react` and TypeScript);
test folders named `tests`, `test` or `__tests__` up to two levels down; `docs/adr/` as protected
when present; the remote's owner as approver. A repository holding only `.git` gets no defaults. A
stack must have a rule (generic or the project's `.harness/rules/stack/`), so the written files
pass the health check. The template's stamps are rewritten to the running version with the
release's own patterns (`vidhi.release.restamp`), and `.harness/project.toml` is filled line by
line, comments kept; the engineer's write areas are the code folders found (else `src/`), the test
folders, `docs/plans/` and `docs/system/`. `.claude/settings.json` is the one merged file: a small
scanner finds object members and only new text is inserted, after the last member, in the file's
indent and line ending (CRLF kept); the result is parsed and compared with the expected data
before it is used. Every other existing file is kept and named.

**GitHub** (`vidhi.services.github_settings` through the `gh` adapter `vidhi.adapters.github_cli`, ADR 0004). All reads and writes run `gh api` (exec form, body on
stdin), so the command never holds a token. A refusal's text is passed through
`secretscan.mask`. Changes, in order, each shown with today's value and asked: the approvers'
variable (compared as a set of logins), `VIDHI_AGENT_SLUG`, and the ruleset `vidhi: default branch`
(target `~DEFAULT_BRANCH`, PR with 1 approval, required check
`test-guard / test-guard`, then the project's own checks from `[project] required_checks`, then any
check the existing ruleset already asks for; bypass `RepositoryRole` 5 only), created or updated by
name. The setup command asks for those names (`--checks`; default: the check runs on the default
branch's latest commit, read by `found_check_names`) and reads them back from the settings file
before the GitHub part, so a settings file kept as it was is the one that counts. Then the metrics branch's
ruleset and environment (`vidhi.services.metrics_settings`); an existing environment keeps its wait
timer and reviewers. Last the labels (`vidhi.services.label_settings`, from the one list in
`vidhi.core.labels`): read page by page, compared without regard to case, one change with one
`POST labels` per missing label. `Change.try_all` makes it go on after a refusal and name each refused
label. Labels that cannot be read block the change. A setting
already in place is not asked. The protection counts as in place when the branch's active rules
(`GET rules/branches/<b>`), from rulesets that only the admin may bypass, include the PR rule, both
harness checks and every project check. Classic branch protection is not read.

**harness-doctor --github.** After the file checks: each variable (missing, empty, a bot among the
approvers, a malformed slug, an App ID that is not a number), secrets by name (`GET actions/secrets`;
the review's `CLAUDE_CODE_OAUTH_TOKEN` and `VIDHI_AGENT_KEY` must be there; the optional
`VIDHI_AUTO_REVIEW` is not checked),
the protection and the required checks from the same reading, the project's own checks ("project
checks": missing when the list is empty or holds only the harness's checks, which needs no GitHub
read, or when a listed check is not required, all named in one line), and the agent App, which signs in as
the App with the owner's local key (`apptoken.installed_app_slug`: installation lookup and
`GET /app`, no token minted) and compares the slug with the variable. In a project with the metrics caller
it also checks that branch's rules (including that deploy keys may bypass every rule that would refuse the push), the environment
(default branch only, no required reviewer) and the secret's name. One line names every missing label.
A read that fails or is
refused is `not checked`, which fails the run. `ok` lines go to stdout, the rest to stderr.

Known limits: the check name `test-guard / test-guard` follows GitHub's `<caller job> / <called
job>` naming and is confirmed on the first project; not yet run on Windows.

## Review on GitHub (spec 004)

ADR 0005 has the reasons; plan 004 the contract. A project's caller `vidhi-review.yml` runs
`review.yml@vX.Y.Z` on `pull_request_target` (opened, ready_for_review, labeled) and on
`workflow_dispatch` with a PR number. `review.yml` has three jobs:

1. **decide** checks out only vidhi and runs `harness-review decide`. `vidhi.services.review.decide` reads
   the event and the PR (read-only `GITHUB_TOKEN`): by hand always counts; otherwise only opened,
   ready_for_review, or the `re-review` label added by a sender that is not a bot, and only while
   `VIDHI_AUTO_REVIEW` is empty, `on` or `true` (`off` or `false` stops them; any other value
   stops them and fails the job). Then the PR: closed, merged, or a draft for an automatic start
   is skipped; a head repository other than the base repository (or a deleted fork) is a fork.
   The action goes out as `action=review|fork-note|skip`.
2. **fork-note** checks the settings, mints the App token and posts the fork note once (a note
   with the `kind=fork` marker from a trusted account counts as posted). The fork's code is never
   checked out.
3. **review** (concurrency group per repository and PR, queued, 60-minute job limit): `harness-review
   settings` names each missing secret or variable by kind and name (`missing_settings`), then the
   App token (`create-github-app-token@v3`, contents read, pull-requests write, issues read; a
   failure ends the job naming GitHub), the PR's head (`refs/pull/<n>/head`, no stored
   credentials), Claude Code from npm, and `harness-review run` in the checkout.

`harness-review run` first replaces the checkout's `.harness/` and `.claude/` with the default
branch's (`use_default_branch_settings`, from `origin/$VIDHI_DEFAULT_BRANCH`; a folder the default
branch lacks is removed), so the PR's own settings never reach its review (owner decision
2026-12-15). `review_on_github`: a PR no longer open, or any `doctor.check_project` problem, is refused with a
`kind=refused` note before Claude. Otherwise it applies the owner's waiting `block`, `/uphold`
and `/dismiss` comments itself (`apply_owner_commands`; a ledger that cannot be read or saved stops
the review before Claude), takes `re-review` off, remembers the ledger comment (which now holds
those decisions) and the number of label events, and calls
`run_step("review", ..., commands=False)`, so `run_step` does not apply commands again and one
posted since waits for the next step (spec 022). It passes a `ClaudeRun`
holding `plugin_dir` (`--plugin-dir`), `place` (`RunPlace` from `place_from_env`) and a `TimedClaude` (45 minutes from
`VIDHI_STEP_TIMEOUT_MIN`; `run_claude_process` stops the process and keeps its partial output).
After the run, `_unfinished` reads the output: timed out or turn cap means a `kind=unfinished`
note; error text matching `CLAUDE_REFUSED` names the subscription token; any run without a clean
result puts the ledger back (old text by comment id, or delete a ledger the run created). Since
the remembered ledger already has the owner's decisions, putting it back removes only what the
run added, and the replies to those decisions stay true. A
`GitHubError` with status 401 or 403 is named as GitHub refusing the team's access. In all cases
`_put_back_labels` undoes, newest first, every label change by the agent App's login after the
remembered index, except `ai:disputed` and `ai:stuck`, which `harness-ledger` sets under its own
rules with the same token.

In a public repository the caller runs only when an Actions policy allows it (ADR 0008).

Known limits: undoing a label is after the fact; the pattern for a refused Claude token is
inferred from Claude Code's messages; the points ADR 0005 lists as unverified wait for the first
run in a project.

**QA's spec review (spec 037, plan 037).** `vidhi.core.spec_pr` says what a spec PR is (it adds or
changes a `specs/NNN-*.md` and touches only `specs/` and `docs/product/`) and which spec review
findings still block. `review_on_github` picks `spec-review` for such a PR and `review` for any
other, and `decide` lets a spec PR start while it is still a draft; the off switch, the fork note
and the closed-PR checks stay as they were. The gate on `review` refuses a spec PR, so the lead
engineer's review does not run by hand either. In the pipeline `_spec_review` runs `spec-review`
on each new commit, then `spec-answer` while findings are open, and `_approvals` names the blocking
ones instead of asking for the approval; the `design` and `tests` gates refuse the same way. A
finding of the spec review keeps `step` spec-review in the ledger, which is how both tell it from a
code finding on the same PR later. When a spec review finishes with a finding open, blocking or not,
`services.early_spec_approval` answers every `/approve-spec` posted before the first finished spec
review with a `harness-command` marker, and an answered approval never counts; only the first review
does this, so a later round cannot take an approval back. Spec reviews have the
limit of three plus one per `/fix`, but `spec_pr.counted_reviews` leaves out a review that follows
one in which nothing blocking was raised, at most three in a row. Unfinished runs go through the same clean-up as any review. The
spec check prints `find_warnings` after its verdict: more than 12 criteria, and fast, clear, easy
or properly with no number in the criterion.

## Knowledge base

Each project keeps `docs/product/` (what it does, per capability, stable criterion ids) and
`docs/system/` (how it is built). `/spec` updates product pages in the spec PR; `/tests`,
`/implement` and `/fix` update system pages in the code PR. `/review` checks the pages match the
change and treats drift as blocking. Planned, not built: a CI `docs-drift` check that fails a PR
that changes specs without product pages, or code without system pages unless the body says
`Docs: no system change - <reason>` (plan 002), and the generated API reference and AC-to-test map
(spec 002 AC39).

## The pipeline on GitHub (spec 011, plan 011)

`step.yml` runs `harness-pipeline`, which holds every rule; the caller only has triggers. It is on
only while the variable `VIDHI_PIPELINE` is `on`.

- **accept** (`vidhi.services.pipeline`): an approver's `ready` label or gate comment queues the
  feature (its issue): labels `ai:pipeline` and `ai:queued`, and a `harness-pipeline` comment whose
  id gives the queue order. Anyone else's label is noted; their `/uphold` or `/dismiss` gets the
  usual reply. Rulings queue only once no dispute is open, so one fix round follows.
  An approver's `/run-next`, on the issue or the PR, carries on a stopped feature (spec 045):
  accept applies waiting owner commands such as `block` to the open PR, asks `plan_feature` for
  the next move as after a restart, and queues only when there is a step to run; otherwise it
  answers with one comment. It runs even while the pipeline is off, to say so.
  `step.yml` takes vidhi from the input `vidhi_ref` (default: its release tag). vidhi-ai's own
  caller, `vidhi-pipeline.yml`, passes its own commit, so it runs the default branch's harness.
- **run** (`vidhi.services.pipeline_run`): one job at a time per repository (`queue: max`). `claim`
  takes the running feature named by a dispatch, or the next queued one, and works out the next
  step with `vidhi.core.pipeline.next_move` from run records, ledger and gate comments. `run` runs that one step through `run_step`, then stops with one comment or
  asks for the next run, which a later workflow step dispatches (the step running Claude holds no
  token that may start runs). At most 20 runs follow one another.
- **Run names and the status comment** (spec 057): a step runs only in a dispatched run. A comment
  or label run only reads; `accept` then dispatches. `vidhi.services.run_start` works out the
  step before the dispatch and passes its name as the input `title`, which the caller's `run-name`
  shows. `claim` compares it with the step it finds; on a difference it does nothing and asks for a
  new run, which counts towards the 20. A caller file without the input is started without it; any
  other refusal is told to the owner in a comment. `vidhi.services.status_comment` keeps one
  comment marked `harness-status` on the issue and one on the PR, changes only its own, and logs a
  refusal without stopping the step. The words are in `vidhi.core.status_comment`, the step names
  in `vidhi.core.steps`.
- **Team messages** (spec 074): every comment the harness posts to the owner starts with one of
  three lines, `Your turn.`, `The team is working. Do nothing.` or `Done.`
  (`vidhi.core.team_message`). `vidhi.services.team_post.post_team` is the one writer and raises
  for a message with no state; a test lists every `create_comment` in `services/` and fails for
  one that is neither a team message nor on its list of run records, reports and notes. A `Stop`
  holds actions, the problems the owner rules on, a reason and the links to the findings list and
  the run. `vidhi.core.problem_text.explain` writes one problem (title, what happens, why it
  matters, what the team proposes, and a line for each command that rules on it) from the
  finding's plain words, and `in_sentences` is the only place a text is shortened: after a whole
  sentence, never with "...". `next_step._message` adds problems while the comment stays under
  60,000 characters and names the others. The team's last message is shown only through
  `Stop.heard`, in whole sentences, or as "The team stopped and gave no reason."
- **Phase list and merge** (spec 074): `vidhi.services.status_comment.show` adds the phase lines
  of `vidhi.core.phases.phase_lines`, computed from the `PrState` that `pipeline_plan.read_state`
  reads (about six extra reads per status write); a state that cannot be read gives "Not known:
  ..." and nothing is guessed. The pipeline caller also starts on a push to the default branch;
  the `merged` job of `step.yml` runs `harness-pipeline merged`, which finds the merged PRs of the
  commit (`PipelineClient.merged_pulls`) and shows the status comments that already exist on each
  PR and the issues it closes as `Done.`. It creates no comment, so a PR the team never worked on
  gets none. This is unverified on a real merge until the next release.
- **Ticket totals** (spec 067): every run record is posted by
  `vidhi.services.ticket_totals.post_run_record` (team step, product page step, plugin failure,
  terminal interview, failed interview job; a test fails on a writer that posts without it). Nothing
  is stored: it then reads all records of the ticket again, adds them up
  (`vidhi.core.ticket_totals`) and puts one line under the status text of each place, followed by a
  hidden `harness-totals` line. A later status change keeps the line. A cost that is not a finite
  number (a record typed by hand) is left out and named as not known.
  - **Ticket.** The lowest issue a PR closes (else the issue or PR itself), and every PR whose
    lowest closed issue that is. A number that GitHub does not have, or that is a PR, is skipped.
  - **Closing lines** are read in one place (`vidhi.adapters.github_files`) with a CommonMark
    parser (`markdown-it-py`), so examples in code blocks, inline code and comments do not count.
    The pipeline, the totals, the metrics and the export all use it.
  - **Who writes.** The posting client when the record's author is trusted and not an approver,
    else a client made from the agent token or key. With neither, nothing is written and the run's
    log says why, as it does when a read fails. The step's result never changes.
  - **Limits.** The automatic review's token may not write on issues, so the issue's line counts
    its run at the ticket's next run. Two runs of one ticket ending together can leave one run out
    until the next.
- **cleanup**: releases a feature whose run job failed or was cancelled.
- **add-rule**: on a new comment on an issue or PR that starts with `/add-rule`, by a person, with
  the pipeline on or off. It runs `harness-add-rule --number N --comment ID` with the agent App's
  token (contents, pull requests and issues: write) and no Claude. `services.add_rule` checks the
  approver, reads the line (`core.rule_request`), appends `- **B** <rule>` on the default branch's
  copy of the rule file, on a branch named `vidhi/add-rule-<hash>`, opens a pull request that is
  not a draft, and replies. The file is the project's own copy of the rule when it has one, else
  `<name>.extra.md`, or `<name>.md` for a technology the harness has no rule for; `all` is
  `core/architecture`. It refuses while another open rule pull request changes the same file, so
  two never conflict. The review does not start on its own for such a branch that changes only
  rule files. The team suggests the command with `harness-github suggest-rule`. The interview and
  onboarding jobs skip the comment.
- **rerun-guard**: on a new comment on a PR that starts with `/allow-test-change` or
  `/allow-protected-change`, runs `harness-test-guard rerun` (above). It ignores the pipeline
  switch, because it runs no Claude, needs no other job, checks out only the default branch and
  vidhi, and keeps one run per PR (`cancel-in-progress: true`). `harness-doctor` names a missing
  `vidhi-pipeline.yml` in any project but vidhi-ai itself, since this job lives there (spec 024).
- **interview** (`vidhi.services.interview`, specs 026 and 059): on an issue with the `interview`
  label (not a PR), the label event, every comment not by a bot and a `ready` label run
  `harness-pipeline interview --issue N --comment ID --label NAME` (0 for a label), while the
  pipeline is on. Runs on one issue take turns (`vidhi-interview-<repo>-<issue>`, `queue: max`) and
  each reads the issue afresh.
  - **Labels.** Only an approver's label on an approver's own issue starts it. It takes `interview`
    off an issue with `ai:pipeline`, `ai:queued` or `ai:running`, and takes `ready` off an
    interview issue. `accept` queues nothing with `interview` on, so only this job removes labels.
  - **Questions.** `run_step("issue", N)` with `--comments [--short] --draft <file>`. The product
    owner posts the questions that do not depend on each other in one comment (up to 8, numbered, each
    with a recommended answer and an example answer line), reads the reply by number
    and asks again only what was missing or unclear, or writes the draft file in a temporary folder. A run that leaves
    neither, or a draft that cannot be posted, is said on the issue.
  - **Draft.** After a run that ended well the harness checks the file and posts it as one comment
    (`vidhi.core.interview_draft`). A draft whose body misses a part of an issue is not shown.
    `vidhi.core.issue_shape` is the one list of parts, their order and the 300 word limit, used by
    this check and by `harness-issue`; `vidhi.core.named_parts` reads the headings. The visible text
    is the data: a hidden line holds titles,
    labels, milestone, the question count, the length of each body and a check sum. Harness hidden
    lines inside the text are spoilt. The guard refuses a team command that holds the draft line,
    and a draft line a run posted itself is spoilt.
  - **`/create`** starts no Claude run (`vidhi.services.interview_create`). It copies the title and
    body to comments, opens an issue for each further requirement (found again by a hidden line
    among the App's issues), edits the title, body, labels and milestone, records the question
    count, and takes `interview` off. A copy newer than the last `interview` label means a create
    is under way: then only `/create` acts, with the same draft, and finished parts are skipped.
  - **Failure.** A refused part is named in a comment. A failed or cancelled job runs
    `harness-pipeline interview-failed`: it says a `/create` did not finish, or posts a run record
    with unknown usage when the run left none.
  - The job checks out the default branch and vidhi, and its App token has `contents: read` and
    `issues: write`.
- **onboarding** (`vidhi.services.onboarding`, spec 040): on an issue with the `onboarding` label
  (not a PR), the label event and every comment not by a bot run `harness-pipeline onboard --issue
  N --comment ID` (0 for the label), while the pipeline is on. Runs on one issue take turns
  (`vidhi-onboarding-<repo>-<issue>`, `queue: max`). `vidhi.core.onboarding.next_onboarding_move`
  decides on plain data: nothing on a closed or unlabelled issue or a label last put on by a
  non-approver; the label, or an approver's own comment, starts one run; any other comment starts
  nothing. A run is `run_step("onboard", N)` with `--comments`, so the run record lands on the
  issue. The job's secrets are the agent App's key and the Claude token, nothing else.
- Review findings, blocking or not, are triaged and fixed before `qa` runs. By hand, `harness-step qa`
  is refused until the review has seen the current code and has nothing open
  (`vidhi.services.qa_gate`). Both use `vidhi.core.reviewed.looked_at`, which allows a later commit
  by `page-status` only.
- Self-check: after `implement` or `fix`, `vidhi.services.self_check` compares the checkout's commit
  with the PR's commit when the work began, which is the first of the unfinished runs before it. When
  code was pushed, one of the team's comments from this run needs an answer under
  "What else uses this" and one under the id of each finding the run resolved
  (`vidhi.core.self_check`). What is missing is posted, the run is recorded with `outcome=error`, and
  each finding left out gets back its status from before the run, so `fix` runs again. A run cut off
  by its turn cap gets the same clean-up. A fix run that is not finished still counts as a round.
- Step result: after a run that Claude finished, `vidhi.services.step_result` looks only at what the
  run left: comments of trusted accounts newer than its start, the findings it added, and the PR
  or commit there now (`vidhi.core.step_result`). `spec` and `bug-repro` need an open PR that closes
  the issue or a comment on it; `plan` a comment; each review its comment with the hidden line of its
  kind; `walkthrough` the one of the current commit, which must also have every part in
  `vidhi.core.document_parts` and name at most 10 files under "Where to look", or a comment says why
  it does not count. A comment with only a hidden line, or one of the
  harness's own, does not count. A review's hidden line must also name as many findings as it added;
  older findings of that step that are still open may be counted too, and the check is left out when
  the loop was stopped. Otherwise the run is recorded with `outcome=error` and does not freeze the
  tests, a review's added findings are taken back, and the outcome says what is missing, the
  last message and the pushed branch. That becomes the reason in the message to the owner. When a
  step finished but the next move is to stop because it pushed nothing or opened no PR
  (`Move.quiet`), the stop shows the last message. A plan revised by an unfinished run counts
  as revised in the next one.
- Open test findings go to triage unless triage already ran after the latest run of a step that
  reports findings (`FINDING_STEPS` in `vidhi.core.steps`: `review-tests`, `bug-check`, `review`,
  `qa`); then the pipeline stops with "Findings are still open after triage" (spec 023).
- What the owner does at a stop: a `Move` is a step or a `Stop` (`vidhi.core.next_step`), and a `Stop`
  cannot be made without something to do. It holds the actions, the reason and what comes after:
  `run-next` adds "Comment `/run-next` to carry on", `itself` means the last action carries on alone,
  and `nothing` means the team is finished. Every stop is posted as one comment that starts "What you
  do now", on the open PR when there is one. No other comment asks for something. A test causes
  every stop once and fails when the code has one that it does not know.
- On the owner's computer `harness-step` calls `vidhi.services.tell_owner` after a numbered step. It
  reads the same next move, changes no label, and posts and prints the message with
  `/vidhi:run <number>`, but only when the owner has to act. For a PR step this needs a PR labelled
  `owner:ai` that closes an issue.
- Questions to the owner: the spec step (on the issue), the plan step (on the PR) and the interview
  on GitHub ask only through `harness-questions` (`--step spec|plan|interview`,
  `vidhi.services.questions`). `ask` reads a JSON list, or `{"questions": [...], "details": "..."}`,
  from standard input. Each question needs `question`, `recommended`, `problem`, `example` and either
  `choices` (`answer`, `get`, `cost`; `recommended` is one of the answers) or, for a design choice of
  the plan step, `options`. `vidhi.core.questions` checks them and names every gap together.
  One layout, `vidhi.core.question_layout`, writes every comment: the number of answers, where the
  ticket stands (its title and what follows for that step), each question with its recommendation,
  problem, example and choices, then the details and an example answer. The questions' data is kept
  in a hidden `harness-asked` line (`vidhi.core.question_record`), so an open question is written
  again whole under its number; comments made before this line existed are still read from their
  text. `ask` sets `ai:needs-human`, except for the interview, which has no state line, no label and
  no `/run-next`. `answered` strikes questions out in every comment that asked them.
  `harness-github open` refuses while a spec question on an issue the description closes is open.
  A session run by hand in a project with `.harness/project.toml` is shown `rules/hand-run.md` at
  its start (a project can extend it like any rule).
  The comments are the only record: a question is open while it is not struck out, numbers go on
  from the highest one used, and only trusted accounts count. The message at the stop repeats the
  example.
- A review that the pipeline did not start posts its own note when it left no result.
- Stops: a failed step labels `ai:needs-human`; a refused token or reached limit labels
  `ai:pipeline-halted` and starts nothing until the owner restarts; a PR changing `.harness/` or
  `.claude/` is not run.
- A gate frees the running slot; the gate comment or `/run-next` queues the feature again.
- The automatic review skips a PR labelled `ai:pipeline`, except when a person adds `re-review`.
  Every stop but a finished PR takes the label off.
- A queued feature needs the harness's queued comment and an approver's `ready` label event, so a
  label alone starts nothing; the guard blocks a role from adding the pipeline's labels.
- A PR belongs to the lowest issue it closes by a closing line (`Closes`, `Fixes` or `Resolves`
  at the start of a line, outside code and comments). A number that is a PR, or that GitHub does not
  have, is skipped. A PR that closes several issues is *shared*: the higher ones have no work started
  while it is open and they have no PR of their own (`vidhi.services.issue_prs`).
- A bug's product row is marked built only when its PR has a closing line for every bug the row
  names.
- A tests run whose mechanical checks fail is recorded with `outcome=error`.
- Not yet run on GitHub; plan 011 lists what is unverified.

## The architecture review (spec 014, plan 014)

`architecture-review` is a team step of the lead engineer, run on an issue that becomes the report
(`ISSUE_STEPS`), so `run_step` writes its run record there like any other step. `architecture.yml`
has four jobs by event; the caller `vidhi-architecture.yml` holds only triggers.

- **start** (`workflow_dispatch`, `harness-architecture-review start`): refused unless the run is on
  the default branch (before the agent's key is used) and the triggering actor is an approver.
  Opens the issue (label `ai:architecture-review`, a `harness-architecture-review` marker with
  `state=running`), runs the step, then judges what is left: the checkout must be unchanged (same
  `git status` and HEAD as before), a draft comment from a trusted account must exist, findings with
  no Evidence are dropped (ids are not reused), and `check_report` must find nothing wrong. Then the
  draft becomes the issue body (`state=complete`), with a note when the verdict is longer than
  asked (`verdict_note`; a long verdict is no longer a refusal). Otherwise the body says the review
  did not finish and why and the issue is closed as not planned. When the run ended cleanly and the
  harness refused the posted draft, the body also shows that draft under `## Refused report (not a
  complete report)`, defused and cut to fit, and the team's last message is not printed; a run
  that failed or changed files shows no draft. The draft comment is deleted either way.
- On the owner's computer (`GITHUB_ACTIONS` not `true`) the same command runs: the actor is the
  login of `GITHUB_TOKEN` (`viewer_login`), the agent token and slug are minted from the App key
  (`with_agent_token`) and set as defaults, the default-branch rule does not apply, and the run is
  recorded as local with the installed plugin.
- The lead engineer splits the source files into groups of at most 15 and hands each to a helper,
  the plugin agent `vidhi:architecture-reader` (`agents/architecture-reader.md`, tools Read, Grep
  and Glob only, so it cannot change anything), through Claude Code's Agent tool. Helpers run in
  the same Claude Code process, so the role, the guard hook and the deny rules apply to them, and
  their tokens and cost are in the run's result message (`modelUsage`, `total_cost_usd`), so the
  run record includes them. Each helper returns notes with evidence and a `Files read:` line.
- Coverage is `Read N of M source files.` and a `Files read:` line naming the N files, or `all`.
  `check_report` refuses a name that is not a source file or is named twice (each named once) and a
  count that does not match; the published body adds the files not read, worked out from the
  harness's own list (`files_not_read`). A refused report's problems are listed one per line on the
  closed issue.
- The reviewer posts its draft with `harness-architecture-review draft <issue>` (text on standard
  input), not with `gh`, because the tool guard refuses backticks and owner-command words in a
  shell command. It is accepted only on a running report opened by a trusted account.
- The reusable workflow takes an optional input `vidhi_ref` (default: the version it belongs to,
  stamped at release) for the harness checkout. A project leaves it alone; vidhi-ai's own caller
  `.github/workflows/vidhi-architecture.yml` calls `./.github/workflows/architecture.yml` with
  `vidhi_ref: ${{ github.sha }}`, and `.harness/project.toml` holds its settings.
- A single `settings` job runs `harness-architecture-review settings` (`vidhi.services.architecture_settings`)
  and the review and raise jobs wait for its `ready` output. It names each missing variable
  or secret (approvers, App ID and key, and for a review started by hand Claude's token). A review
  started by hand fails there with that message; a comment event skips the work with a note. No
  pull request event starts the workflow, so a public repository needs no Actions policy for it
  (ADR 0009). The inputs and secrets
  of the reusable workflow are `required: false` on purpose: a required one would fail the caller
  with GitHub's generic message before this check can name the value and where to set it.
- **cleanup**: closes a report issue still marked running after the start job failed or was cancelled.
- There is no reminder that a review is due (spec 033): the owner starts a review when they want
  one. An old `[architecture-review] remind_after` setting is ignored, and `harness-doctor` prints
  a note naming it without failing.
- **raise** (`issue_comment`): an approver's own `/raise A2 A5` on a finished report made by a
  trusted account makes one issue per finding (quoted with `@`, `#n`, markers and owner commands
  broken, so a finding cannot notify or forge), links both ways, and never makes a second issue for
  the same finding.
- "The last review" is the newest complete report whose body a trusted account wrote; a review that
  did not finish is never it. From the second review the report must say, for every earlier finding,
  fixed or still open.
- The checks on the report are about shape and honesty (counts, lists, ranks, evidence present), not
  whether a finding is right; the verdict length is checked by size, not by counting sentences. The
  harness cannot prove a file was read.
- First full run on vidhi-ai (2026-12-20, issue 106): the settings check, the App token, Claude
  Code from npm with the subscription token, and the run record posted by the agent App worked; the
  reviewer stopped after 4 turns with no draft, so the report says it did not finish. The cause is
  not known: a public repository keeps no transcript. Plan 014 lists what else is unverified.

## Guard (built, port PR 2)

`vidhi.core.guard.decide(role, tool, input, project)`; `harness-hook` wraps it and exits 0 or 2, never 1.
In order: no role allows everything; read-only tools pass; unknown roles are blocked; file writes
must be inside the role's areas and outside the floor, the project's `forbidden` and `owner_only`
lists; shell commands are checked best effort for writes into protected paths, command
substitution is always blocked, and `gh pr merge`, `gh pr review --approve`, merge or approve
calls through `gh api` (REST or GraphQL `mergePullRequest`/`enablePullRequestAutoMerge`), `git
push` to `main` or `master`, and every `gh auth` command are blocked for every role. The merge check
skips wrappers (`env`, `command`, `sudo`, `VAR=x`), drops global flags (`gh -R`, `git -C`) wherever
they stand, accepts approve-flag clusters (`-ab`, `--approve=true`), and reads inline code
(`bash -c`, `python -c`) as text.

The harness's own commands may name protected paths only when they are the program that runs
(`uv run harness-x`, `uvx --from <plugin> harness-x`, `harness-x`), not when `harness-` is just one
of the words. A segment with an interpreter anywhere in it (`uv run python -c`, `node -p`) is
searched as text for protected names.

Paths are matched case-sensitively, from the repository root: `CLAUDE.md` and `.env*` in the floor
protect only the root files, not `backend/CLAUDE.md`. A project lists subfolder copies in its own
`forbidden` list if it wants them protected.

Known gaps (the branch ruleset and the owner's review are the backstop): a bare `git push` while on
`main`, `gh api --input <file>` with a merge body, and merge calls made with `curl` or a script file
are not caught.

Secret reads (spec 001 AC25), checked before anything else for a role:

- Tools: the paths given to Read, NotebookRead and Grep, and Grep's `glob`. Glob only lists names
  and is not checked.
- Shell: every word that may be a file, read-only commands included, after unwrapping `<.env`,
  `@.env`, `--file=.env` and `~`. Words with `*?[` are tried against sample secret names. `ls`,
  `echo`, `printf`, `test` and `stat` may name a secret; grep's and rg's pattern argument is not a
  file, but `-f` is.
- Code: a segment with an interpreter anywhere in it (`uv run python -c`, `env python3`,
  `node -p`), and any command with a heredoc (`<<`, `<<<`), is searched as text for secret names;
  a dotted name such as `server.key` counts only after a quote, slash or space.
- Secret means a file named `.env`, `.env.*`, `*.env`, `.envrc`, `*.pem`, `*.key`, `id_rsa*`,
  `id_ed25519*`, `id_ecdsa*`, `id_dsa*`, `.git-credentials` or `.netrc`, anything under `.ssh/`,
  `.config/gh/` or `GitHub CLI/`, or a path in the project's `[paths] secrets`. Case is ignored and
  backslashes count as slashes, for Windows and macOS. `.env.example`, `.env.sample` and
  `.env.template` are readable.

Known gaps, kept on purpose and pinned by a test where possible: a broad search (`grep -r KEY .`,
Grep with only a folder path, globs like `*` or `*.*`) can still open a secret inside the folder;
the minimal environment, the CI secret scan and masking (port 4) are the backstop. For a program
that is not on the list below, commands are split on `;` and newlines before quotes are read, so
`python -c "a; b"` is blocked as unparseable.

Quoted text (`vidhi.core.shell_text`): the guard follows the quotes, comments, redirects and heredocs
of a command. In single quotes, and in a heredoc whose marker is in quotes, `$(`, backticks and
separators are text when the program only passes text on: `gh`, `git commit`, `git tag`, the harness's
own commands, `echo`, `printf` and `cat`. For every other program, and when the quotes cannot be
followed (an unclosed one, `$'...'`), they count as code. The refusal of a substitution says how to
pass the text. The code in `eval`, in a git alias (`-c alias.x=`, `git config alias.x`) and in
`gh alias set` is checked like the code of `bash -c` (`vidhi.core.shell_forms.hidden_code`), and so is a
command after a bracket, `if`, `for`, `while`, `case`, `!`, a function head, a leading redirect or a
wrapper such as `timeout`. Known limits: a command held in a variable, `xargs` with a program other
than a shell that is fed by text, a script the team writes and then runs, and git settings other than
an alias that name a program (`core.pager`).

Heredocs: before the command is split, each heredoc's text, from the line
after `<<EOF`, `<<'EOF'`, `<<"EOF"` or `<<-EOF` up to its end line, is set aside and never read as
commands, so prose with apostrophes goes through. One starts only where the shell starts one: not in
quotes, in a comment or after a backslash. The whole command, heredoc text included, is
still searched for secret names, owner commands and `HARNESS_ROLE`, and unquoted heredoc text for
`$(` and backticks. The `<<EOF`
word is replaced by a marker, so a shell or interpreter fed a heredoc with no script named is
blocked as unreadable code, like one fed by a pipe. A heredoc with no end line is blocked. The base
list reads the same command lines, so text such as `curl` inside a heredoc is not a command.

## Rule resolution (built, port PR 2)

Generic rules in the plugin's `rules/`: `core/*.md` for every role, `roles/<role>.md` for one role,
`stack/<name>.md` for each language or framework in the project's `[rules] stack`. The project's
`.harness/rules/` uses the same names: `<name>.md` replaces, `<name>.extra.md` is appended, both
is an error naming the rule. A stack entry with no rule file is left out, and the output and the
health check say "No rules for <name>."; an extra with nothing to extend is still an error. Output is sorted by
name, each rule headed `## <name> (<source>)`, followed by `rules-hash: <12 hex>`. The generic
folder comes from `VIDHI_RULES_DIR`, else `$CLAUDE_PLUGIN_ROOT/rules`, else the copy bundled in
the package (`vidhi/_rules`, port PR 7), else the repository's `rules/` in a development checkout;
a missing folder is an error, never an empty rule set. `harness-rules show` rejects a role the project does not define.
Stack rules come out in name order (after `roles/`), not the order the project lists them. Headings do not yet carry
the plugin version; that comes with `vidhi_version` and `harness-doctor`.

## Settings (built, port PR 2)

`vidhi.core.project.load_project` reads `.harness/project.toml` (v1 schema plus optional
`[rules] stack` and `[paths] secrets`) and puts the floor ahead of the project's `forbidden` list.
Port PR 3 adds `[[runners]]` (`prefix`, `cwd`, `command` with `{path}`: how to run one test file,
for the bug-fix regression check) and checks every `[caps]` value is a whole number instead of
converting it: whole numbers from 1, not `true`, `0` or `"60"`. A runner needs a non-empty
`command`, and its `prefix` and `cwd` are matched by whole folder names, so `pkg/` never matches
`pkg_other/`.
Spec 008 adds an optional `[models]` table, step name to model, like `[caps]`. A key must be one
of the team's steps and a value a non-empty string; anything else fails loading with the setting's
name and the list of valid steps, so every command, `harness-doctor` included, stops on it. Model
names are not checked against a list, because Claude Code's names change between releases.
The approver list is read by `vidhi.config.env.approvers` (port PR 6, row 1): the logins in the variable
`owner_variable` names, separated by commas, spaces trimmed and empty entries skipped. Unset or
empty means no approver; a login ending in `[bot]` raises `ValueError` naming the variable.
`vidhi_version` (port PR 7) is an optional string when loading, so older settings still load;
`harness-doctor` fails a project without it.

## Finding ledger (built, port PR 3)

`vidhi.core.ledger`. A `Finding` (id `P1`/`R1`/`T1`/`S1`/`D1`, step, round, blocking, confidence, rule, file and
lines, evidence, bug, security, repro, status, reply, note) is validated field by field on the way
in, from agents or from the PR comment. A `Ledger` is an immutable tuple of findings; `add` refuses
a duplicate id, `move` allows only the status moves in `MOVES` (`open` to `accepted` or
`disputed`; `disputed` to `upheld` or `dismissed`; `accepted` and `upheld` to `resolved`). A spec
finding the product owner could not close in two answers to one review (`given_up`) may also be
dismissed by an approver. `move` refuses
any team move to `deferred` (only `Ledger.defer`, called for the owner, does that), and resolves a bug only after the regression check. Lines must make
sense: `line_start` from 1, `line_end` not before it, and no `line_end` without a start. An unknown
id is answered with the ids still open to a move. The ledger lives
as one JSON block in one PR comment per project (`<!-- harness-ledger v1 project=<id> -->`);
`save_ledger` edits that comment in place through a `CommentStore` (GitHub in real use, a fake in
tests). Reading accepts Windows line endings, and a broken block (bad JSON, not a list, an entry
that is not an object, a duplicate id) fails with a clear error. The `harness-ledger` command that
agents call arrives with `harness-step` in port 4.

Not enforced yet: "only the harness changes the ledger" (REV-9) is a convention in this port. Anyone
with write access can edit the comment by hand; the harness refuses what it cannot read, but it
does not yet detect a valid-looking hand edit. Detection (comparing with the last version the
harness wrote) is planned with `harness-ledger` in port 4.

## Evidence check (built, port PR 3)

`vidhi.core.evidence.admit(finding, round_number, changed)` returns the finding as it will be posted. A
blocking finding is downgraded to non-blocking, with a note saying why, when it cites no rule, AC
or ADR; has low confidence; claims a bug without a repro; or, from round 2, sits on lines the fixes
did not change and is neither a proven bug nor a security problem.

## Loop stops (built, port PR 3)

`vidhi.services.fix_loop`:

- `check_regression` proves a bug fix: the new test, copied into a temporary git worktree of the
  commit before the fix, must fail there and pass on the fix. The command comes from the project's
  `[[runners]]`, never from an agent. The person's own checkout is never touched. The fix commit
  is resolved first (`--end-of-options`), so an option-looking value is refused; the test must
  be a regular file in the fix commit, and nothing is created, written or run when a folder or
  file on its path is a symlink in either checkout, so a link cannot redirect the proof; a runner
  folder that does not hold the test gives a clear result. Both runs follow "Test runs".
- `find_reverts` stops the loop when the latest fix removes lines an earlier fix in the PR added.
  Commits are resolved first, as above. The diff is asked for in a fixed format whatever the
  person's git settings (through `vidhi.adapters.git`), and file names come from the `---`/`+++`
  header lines, with quoted names decoded. Known limits: it compares trimmed line text, so a
  moved line counts as removed and re-added; and blank lines are ignored.
- `matches_resolved` names a resolved finding with the same rule and file and overlapping lines,
  so a problem coming back is caught instead of argued again.

## Test runs (spec 063, plan 063)

`vidhi.services.test_runner.CheckRun` is the only way the harness runs a project's tests; the red
check and the fix proof each make one per check. It picks the way through
`config.wiring.uses_containers`: containers when `GITHUB_ACTIONS` is `true` or `VIDHI_ISOLATE` is
set, else this computer. A team run is given `VIDHI_ISOLATE` only when the harness is on GitHub, so
`harness-ledger` there uses containers too. One file may run for 10 minutes and one check for 25. A
stopped run is neither a failing test nor proof of a fix. A report is read only when it is an
ordinary file of at most 10 MB.

**On a computer** (`adapters.local_runs`): the file runs where the caller has it, with a new empty
home folder and only the basic settings a program needs to start. The command and what it started
are stopped at the time limit and when the harness is told to end; programs left by a run that ends
by itself are stopped too, except on Windows. A program that starts a session of its own escapes
this. A test there can still read a key from the harness's own process or a file by its full path.

**In containers** (`services.container_runs`, `adapters.docker`, the only code that calls docker):
for each kind of test and checkout, the checked-out commit is written into a new folder
(`git read-tree` and `checkout-index` with their own index), and the file under test is copied over
it, never through a link. No git hook runs while the copy or a temporary worktree is made. An
install container with network makes it a one-commit repository and
runs the runner's `install` command. Each test file then runs in its own container with no network.
The installed folder is mounted as the lower layer of a Docker overlay volume
(`docker.overlay`), so it is only ever read: what a test writes goes to a layer that is thrown away
with the file. It keeps the files' times, so tools such as `uv run` do not build the project again.
It needs Docker on Linux, as GitHub's runners have. The plan's shared folder is replaced by this.
Containers run as the harness's user (`nobody` if that is the administrator), with no extra
privileges, 512 processes, 4 GB and a home folder of their own, and are removed afterwards. Docker
is asked whether memory ran out, because a child process ended for memory can leave the exit code
at 0. A run that judged nothing gives no verdict, so it is never taken for a failing test: docker
failed or stopped answering, the command could not start or was killed (exit 125, or 126 and above).
A run with no report is refused by the checks, which name the report setting. Installing has 15 minutes, taken from the check's 25.

**Services** (`services.test_services`, plan 065): a kind of test can name services
(`core.service_settings`). For each test file a holder container with no network is started, each
service joins its network with the image's own command and user, never privileged, with no folder
of the machine, 4 GB and 512 processes, and the test joins the same network, so they meet at
`localhost` and there is no way out. Each service's `ready` command is run inside it until it
succeeds, 2 minutes at most. A service that cannot be fetched, stops, is not ready or runs out of
memory, before or during the test, gives no verdict. Everything is removed with its stored data.

**Settings** (`services.test_settings`): in containers, images and commands come from the default
branch, read through the GitHub API from the repository `GITHUB_REPOSITORY` names. Before a step in
`core.steps.TEST_STEPS` starts Claude, `setup_problem` checks that each runner has an image with a
digest (`[tests] image`, or the runner's own `image`), that docker answers and that each image can
be fetched and holds git. If not, the step stops and says why.

This protects what the harness starts. The team's own commands run in a container of their own on
GitHub (see "The team's container").

**Images** (`core.images`, `services.images`): `adapters.registry` asks an image's registry for the
digest of a tag and the day a build was made, signing in without a name when asked to.
`harness-init` (`services.setup_images`) writes digests and install commands into
`.harness/project.toml`, changing only that value (`core.toml_text`). `check_project` fails a project
with the harness's workflows and a kind of test with no pinned image. `harness-doctor` adds a line
for an image over 60 days old, marked `::warning::` on GitHub so it shows on the checks.

The harness sets Claude Code's command limit to 30 minutes, and the jobs in `step.yml` and
`review.yml` that run a step may take 120 minutes (walkthrough, interview and onboarding: 90, 60 and
60), which leaves room for the image, services and installs before Claude's own time limit starts.
`architecture.yml` gives its review 120.

## The team's container (spec 066, plan 066)

Every start of Claude on GitHub goes this way: pipeline steps, the interview, onboarding, the
walkthrough, the review and the architecture review. `cli.claude_run.boxed_claude_run` builds the
run (`services.claude_run.ClaudeRun`, with its `box`), and `harness-step` refuses to run a step on
GitHub. On the owner's computer nothing changes. The workflows set `VIDHI_DEFAULT_BRANCH` and
`VIDHI_PLUGIN_DIR` and install Claude Code 2.1.358, the version this was tried on.

`review.yml` still takes the harness from the tag `v0.2.0`, so reviews through it get no container
until a release moves that tag.

The plugin check (`BoxedStep.check`) stops the step before any work when the default branch, the
plugin folder, the default image or Docker is missing, or the image cannot be fetched. It then
starts Claude Code in an empty folder, with a copy of the plugin and the same locked settings as a
step, and no container.

Claude Code and its file tools run outside the container. Only the team's commands run inside.

`services.box_step.BoxedStep` is called like `adapters.claude_cli.run_claude_process` and does a
whole step this way. It fetches the default branch first and takes the image, the websites
(`[network] allowed`), the services and the kinds of test from it. It stops before any work when no
default image is named or two kinds of test give one name different values. Services run as in the
tests' containers, and the step's container joins their network. Each kind's `install` runs inside,
through the proxy (`services.box_work`).

`services.team_box` starts the container and the proxy. The container has no Claude Code, no sign-in
and no key. It sees the team's clone, the team's temporary folder, and read-only copies of the
plugin, the harness and the default branch's settings, each at the same path as outside.
`adapters.team_clone` makes the clone, which shares no file, setting, hook or credential with the
harness's checkout. The proxy (`adapters.door`) opens listed websites and runs the harness's own
commands outside; it passes on nothing else.

`services.box_claude` starts Claude Code outside, in the clone:

| Setting | Value |
|---|---|
| `CLAUDE_CODE_SHELL_PREFIX` | the command wrapper, so every shell command runs inside |
| `VIDHI_BOX` | the folder that describes the container, which the container cannot see |
| `HOME`, `TMPDIR`, `CLAUDE_CODE_TMPDIR` | private folders, not mounted in the container |
| `GIT_DIR` | a path that is no repository, so Git outside never reads the clone's settings |
| `UV_NO_CONFIG` | `1` |
| `VIDHI_SETTINGS_ROOT` | the default branch's settings |

It gets the Claude sign-in and no GitHub token or App key. It is run with `--setting-sources ""`
and `--strict-mcp-config`, loads the plugin copy, and is told where the settings and the team's
temporary folder are. The default branch's `CLAUDE.md` goes to it as added instructions. It has a
process group of its own, which is ended with it.

While Claude runs, `services.box_watch` looks for the `broken` mark, a stopped container, a missing
wrapper, a proxy that does not answer several times in a row (not counted while frozen) and a freeze
older than any file tool takes. On one of them it leaves the mark, removes the container and ends
Claude Code. It looks once more when Claude ends. The step stops with `The guard stopped working, so
the step stopped.` when the guard left the mark, else `The container could no longer be used, so the
step stopped.` The harness releases any freeze before it installs and before it takes commits out.
A run that Claude Code ended because a hook could not run (`hook_stopped`) counts as a stopped
guard too, and so does a crash of the guard.

Bringing work back, the branch, commit and bundle are not trusted. The checkout moves only to the
commit the bundle ends at, only when it builds on what the branch held, never onto the default
branch and never over a file git does not keep. What was not committed is dropped, except that a
step with no new commit leaves the checkout untouched, so the default branch's settings laid over a
pull request stay. The harness ends the container before it reads the team's commits, and keeps
what Claude said when they cannot be taken. A container failure makes the run an error with its
reason; a review then puts the findings list back. The websites, requests and files that were
refused are named in the run record. The one file the harness waits for, the interview's draft, is
passed as `BoxSettings.returned`, so the guard lets it be written, for that run only.

## File tools beside a container (plan 066)

Claude Code and its file tools stay outside the container, so the guard decides where a file tool may go. This is off unless `VIDHI_BOX` names a
folder that describes the step's container (`services.box_guard.save_box`). The folder is not
mounted in the container.

- Before a file tool (Read, Write, Edit, MultiEdit, NotebookRead, NotebookEdit, Glob, Grep) the
  guard runs `docker pause`, then checks, so no command can swap a link between the check and the
  read. `PostToolUse`, `PostToolUseFailure` and `PostToolBatch` release it. A refused call releases
  at once. Calls side by side are counted in a locked list (`adapters.freeze`), and the container
  runs again after the last one.
- `core.file_reach` follows each path link by link. It may end in the clone, the team's temporary
  folder, or (to read only) the read-only places and the session's task output and tool results.
  A file the harness waits for may be written. A path through `/proc`, starting with `~`, or with
  unseen characters at its ends is refused, and so is a search pattern that could leave its folder.
- The role's rules are asked about the path as given and about where it ends, so a link cannot
  rename a secret file. They take the step's temporary folder and the awaited file as places the
  role may write (`Project.outside_writes`, set by the hook), because the hook's own temporary
  folder is Claude Code's.
- Tools are named one by one. `WebFetch`, `WebSearch`, a helper in its own worktree, a watch of a
  network address and any unnamed tool are refused.
- When the container cannot be frozen or released, or the list cannot be read, the folder gets a
  `broken` file and every later call is refused, and the step ends.
- With a container, the hook runs no Git on the clone. The check that the approved plan is unchanged
  happens at the push outside.

The command wrapper (`services.box_shell`, started by the script from `wrapper_script`) is what
`CLAUDE_CODE_SHELL_PREFIX` names. It waits while the list is not empty, runs the line with
`docker exec` and only the container's own settings, and tries again when a freeze stopped the
start. Inside, `adapters.box_supervise` says on its error output that the command started, and ends
everything the command started when the wrapper goes away. The folder a command ended in goes back
to Claude Code only when it lies in the clone or the team's folder. A command that cannot be run
leaves the `broken` mark, and nothing ever runs outside.

**The automated check** (`checks/`, the `team-container` job of `ci.yml`, `uv run pytest checks`).
The real Claude Code of the version the workflows install runs one step with a stand-in model
against the real guard and a real container: the commands find no made-up key and reach only the
listed website (stood in for by the check), and the file tools are tried on every permitted place,
on places outside, through links, and while a command swaps a link. Docker's events show that each
judged call froze the container. It needs Docker, uv and Claude Code, so the ordinary test run does
not collect it.

A retry of an issue step on GitHub starts the team's clone on the branch an earlier run pushed: the
for a spec the latest `spec-` branch a trusted comment names after "Its work is on the branch", for
a bug `bug-<issue>`. The step may push that branch again.

## Third-party libraries

Each library outside the standard library is approved by the owner and recorded in an ADR
(PyJWT in ADR 0001, `httpx` in ADR 0003).
These rules say how it is used.

### PyJWT[crypto] (port PR 6)

- Imported only in `vidhi.adapters.app_token`, to sign the agent App's RS256 JWT; the `crypto` extra brings
  `cryptography`, which RS256 needs. Pinned in `uv.lock`. Approved by the owner on 2026-12-07
  (ADR 0001 section 6).
- The key is read from the file `VIDHI_AGENT_KEY_FILE` names, only inside `mint_agent_token`,
  and never logged, put in an error message (`raise ... from None`) or passed to a run.
- Tests make a throwaway key with `cryptography` and verify the signature with its public key;
  GitHub is an `httpx.MockTransport`.

### httpx (port PR 4)

- Imported only in `vidhi.adapters.github_rest`, the one GitHub REST client. Everything else calls that client.
- One `httpx.Client` per command run, with an explicit timeout, the GitHub API version header, and
  the token in the `Authorization` header only. Never in a URL, a log line or an error message.
- Tests never reach the network: they pass an `httpx.MockTransport` to the client.
- Errors become one `GitHubError` with a plain message at the client boundary (401, rate limit with
  its reset time, other refusals, network failures);
  callers never see httpx exception types.
