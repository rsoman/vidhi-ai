# Plan 082: Plans follow written design rules, and a correction becomes a rule

Technical plan for `specs/082-plans-follow-written-design-rules.md`.

## For the owner

### The problem

Design rules beyond layering are not written down, so a plan is judged by whoever reads it. For
example, nothing says when a class hierarchy is justified. And a correction you make on one ticket
is forgotten on the next.

### How it will work

The design rules are added to the rule files that every step already reads. A plan says which
rules shaped it. To keep a correction, you post `/add-rule python Keep checks in the service.` The
harness opens a small pull request that adds that line, and you approve and merge it.

### What you see, risk and pay

- You see: "Rules applied" in each plan, design notes that block nothing, and a suggested
  `/add-rule` line after a correction.
- You risk: a badly worded rule blocks later work until you remove it from the file. A misspelled
  technology name no longer stops a run; the health check and the plan say it has no rules.
- You pay: longer rules, so a few more tokens on each run (not measured), and one pull request to
  merge per rule.

### Choices

None is costly, so none was asked. `/add-rule` gets its own pipeline job, the only one that may
write files without running Claude, so no existing job gains rights. No team step reviews a rule
pull request, as the spec says. This is two builds: the design rules in this pull request, then
`/add-rule` in the next, so that each stays readable.

### Not tried

- A rule pull request on a real repository with a protected default branch. If its required checks
  never report, you would have to merge it as admin.
- `/add-rule` in a project that has no vidhi workflows: nothing would answer it.

## Build sheet

## How it works

```mermaid
flowchart TD
    C[approver posts /add-rule] --> J[add-rule job, harness code only]
    J --> V{approver, known technology, one clean line, new?}
    V -- no --> R[one reply that says why]
    V -- yes --> B[branch, one appended line, pull request]
    B --> M[owner approves and merges]
    M --> N[later steps read the rule from the default branch]
```

Design rules need no new flow: they are text in `rules/`, which each step already loads. Two
checks are added in code: a plan must have "Rules applied", and must say "No rules for <name>."
for each listed technology that has no rule file.

## Approaches

**A. A command that the harness turns into a rule pull request (chosen).**
- What you get: a correction kept at any stage, with your own words.
- What it adds: one command, one job and a small service.
- What can go wrong: the job holds write rights, so a mistake in its checks writes text you did not
  mean. Your merge is the second guard.
- When this recommendation would be wrong: if projects changed rules so rarely that editing the
  file by hand were enough.

**B. The team opens an issue with the rule text.**
- What you get: no new write rights.
- What it adds: one issue per rule.
- What can go wrong: the rule waits for someone to edit the file, so it is often not added.
- When this recommendation would be wrong: if write rights in a workflow were not acceptable.

For a technology with no rules there is one sensible way: leave its file out of the resolved list
and report it, since every step resolves rules in one place.

## The choice

A, as you decided for the spec. What is given up: the command needs the vidhi workflows, so it does
nothing in a project run only by hand.

## Design

| Part | Its one job | Must not |
|---|---|---|
| `rules/*.md` | say the design rules | repeat what the layer rules say |
| `core/rules.py` | resolve rules and name technologies without any | decide what to print |
| `core/document_parts.py` | say what a plan is missing | read settings |
| `core/rule_request.py` | read `/add-rule`, say why it is refused, choose the file | call GitHub |
| `services/add_rule.py` | check the approver, open the pull request, reply | parse the comment itself |
| `.github/workflows/step.yml` | start the job with write rights | run Claude in it |

The file is chosen in one place, and a new refusal is one more check in `rule_request`.

## What could break it

| Change | What breaks | How likely, from | Handled |
|---|---|---|---|
| A rule file replaced by the project | adding an `.extra.md` beside it stops every step | certain, `core/rules.py` | append to the replacement instead |
| A technology with no general rule | an `.extra.md` has nothing to extend | certain, `core/rules.py` | write `stack/<name>.md` |
| The default branch moves while the job runs | the commit is refused | unlikely | the branch starts from the head just read; say why and show the line |
| A contributor names a branch like ours to skip review | their rules change gets no automatic review | unlikely | skip only when every file is a rule file; the owner still approves |
| GitHub limits on the comment trigger | the job does not start | unlikely | same trigger as `/defer` |

## Reuse

Reused: rule resolution (`core/rules.py`), approver check (`core/owner.py`), commit on a branch
(`commit_files`), the command table that the guard already blocks (`core/commands.py`), and the
accept job's set-up steps. New: creating a branch and finding the open pull request of a branch,
because no GitHub call does either today; and opening a pull request that is not a draft, which the
existing call only does as a draft. The draft stays the default.

## Walkthrough of one case

You post `/add-rule python Keep checks in the service.` on pull request 40. The job reads the
settings from the default branch, finds `python` listed and no such line, sees the project has no
replacement of the Python rule, appends the line to `.harness/rules/stack/python.extra.md` on a new
branch and opens the pull request. It replies "Rule added in #41. Merge it to make it count."

A failure: you post `/add-rule golang X` where the project lists `go`. Nothing is written. The
reply is "The rule was not added: `golang` is not a technology of this project. Use one of: go,
all."

## Rules applied

- Python: layers (the parsing and file choice are `core/`, GitHub writes are `adapters/`, the order
  of work is `services/`), docstrings, files within 300 lines, at most five arguments.
- TypeScript with React: not a technology of this project.

## Parts

- `missing_stack(generic_dir, project_root, stack) -> list[str]` (`core/rules.py`): technologies
  with no rule file. `resolve_rules` leaves them out; an `.extra.md` with nothing to extend still
  raises. `harness-rules show` and the health check print "No rules for <name>." (the health check
  adds how to fix it and does not fail).
- `plan_problems(text, small, no_rules) -> list[str]` (`core/document_parts.py`): "Rules applied"
  after "Walkthrough of one case" in a full plan; each name in `no_rules` needs its sentence on the
  owner's page.
- `RuleRequest(technology, text)`, `read_request(body) -> RuleRequest | str`,
  `target_file(technology, present) -> str` (`core/rule_request.py`): refuses empty, over 300
  characters, a second line, and characters of Unicode category C or a comment mark. `all` goes to
  the architecture rule.
- `add_rule(context, number, comment) -> Outcome` (`services/add_rule.py`): the only writer. The
  branch is named from a hash of technology and text, so the same rule is found again.
- `suggest_rule(context, number, technology, text)` (same module): the team calls
  `harness-github suggest-rule`; the harness writes the line, never as the first line.
- `RuleGitHub` (`core/github.py`): `create_branch`, `open_pull_of(branch)`, `commit_files`,
  `create_pull(..., draft=False)`, `create_comment`.
- `ADD_RULE` (`core/commands.py`): the command may have words after it on the first line.
- `step.yml` job `add-rule`: `contents: write` and `pull-requests: write`, runs whether the
  pipeline is on or not. The interview and onboarding readers skip the command.
- The review start skips a pull request whose branch is `vidhi/add-rule-*` and whose files are all
  rule files.

No difference between operating systems.

## Promises

1. Every project's steps read design rules marked blocking or noted.
2. A full plan without "Rules applied" does not count.
3. A listed technology with no rules stops nothing and is named by the rules listing, the health
   check and the plan.
4. The challenge and code review block a design only for a blocking rule; other design points are
   notes; old breaches are notes.
5. The team's suggestion is never read as the command.
6. `/add-rule` from an approver opens one pull request that only adds that line.
7. Refusals and failures say why in one reply, and a failure shows the file and line.
8. Nothing else on the ticket changes.
9. Hand-run rules, templates, product and system pages and the changelog change with the code.

## Changes

Each step starts with its failing tests.

First build, this pull request:

1. `rules/core/architecture.md`: a "Design" section. `rules/stack/python.md` and
   `typescript-react.md`: design guidance.
2. `core/rules.py`, `cli/rules.py`, `services/doctor.py`: technologies with no rules. The feature
   scenario that expects an error for `rust` changes to expect the notice.
3. `core/document_parts.py`, `services/plan_refusal.py`: the two plan checks.
4. Templates, `skills/plan`, `skills/plan-challenge`, `skills/review`, `rules/hand-run.md`.

Second build, next pull request:

5. `core/commands.py`, `core/rule_request.py`, `core/github.py`, the GitHub adapters,
   `services/add_rule.py`, the CLI commands.
6. `step.yml`, the interview and onboarding readers, the review start, the skills' suggestion line.

## Tests

- AC1, Promise 1: a new project's resolved rules hold the design section with its marks.
- AC2, AC4, Promise 2: the heading is required in a full plan and not in a small one.
- AC3: each language rule has a design heading.
- AC5, Promise 3: no error for a missing rule; the notice; the health check warns and passes; the
  plan without the sentence is refused and with it counts.
- AC6: a new rule file and a listed name appear in the resolved rules.
- AC7, AC8, Promise 4: the challenge and review instructions say it (text pinned).
- AC9, Promise 5: the suggestion comment is not a command and the guard blocks the team's own.
- AC10, Promise 6: an approver's command opens one pull request with one added line; the file choice
  for a replaced, extended and absent rule; a team member's is ignored.
- AC11, AC12, Promise 7: each refusal and a failed write give their reply.
- AC13, Promise 8: a plan approval stands and no step is queued.
- AC14, Promise 9: the hand-run rules hold the points (text pinned).
- AC15: an unrevised approved plan lets the tests step run.

## Non-behavioural criteria

- [ ] Lint, format, types, import rules and tests pass in CI.
- [ ] At least 80% of changed lines covered.
