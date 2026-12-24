# Plan: Prepare every Claude run in one shared way (#252)

For the owner to read before any code. No spec, because nothing a user sees changes (as with
`package-layers.md`).

## The problem

Before Claude starts, the harness decides which sign-in to use, says when a key is billed, builds a
locked-down environment and checks that its own plugin (rules and guard) loads. After Claude ends, it
checks that the guard was really called.

Two places do this, each in its own code:

- **A step** (`run_step`): Claude runs without a person, and its output is read back.
- **The terminal interview** (`run_interactive_step`): Claude opens in your terminal and you answer.

Example: adding the sign-in choice (#244) meant writing the same lines in both.

**A correction.** I said earlier, and wrote in #252, that four flows each prepare a run. That was
wrong. The review on GitHub, the architecture review, the walkthrough, the interview on GitHub,
onboarding and the pipeline all go through `run_step`. Only the review and the architecture review
add one thing: they check the sign-in early, before they change anything, and `run_step` then checks
it again.

This makes the problem smaller than we thought, and it changes my recommendation.

## How it works today, and what would be shared

| Step of a run | Step | Terminal interview | Shared? |
|---|---|---|---|
| Decide the sign-in | a problem stops at once | listed with the other problems | the decision, not the report |
| Say a key is billed | yes | yes | yes |
| Build the locked-down environment | yes | yes | yes |
| Check the plugin loads | on failure, posts a failed record | on failure, stops | the check, not the report |
| Start Claude | hidden, output kept | in your terminal | no |
| Check the guard was called | marks the run failed | exit code 1 | the check, not the report |
| Record the run | on the pull request | on the issues created | no |

## How it would work

```mermaid
flowchart TD
    A[Flow decides the sign-in, once] --> B{Problem?}
    B -- yes --> R[Flow reports it its own way]
    B -- no --> C[Shared: say billing, build environment, check plugin]
    C --> D{Plugin loads?}
    D -- no --> R
    D -- yes --> E[Flow starts Claude its own way]
    E --> F[Shared: was the guard called?]
    F --> G[Flow records and reports]
```

The flow keeps what differs. The shared part is one function that hands the flow a prepared run and
cleans up afterwards:

```python
with prepared_run(project, source, step=step, model=model, plugin_dir=folder, signed=signed) as run:
    if run.problem:
        ...  # report it the way this flow reports
    else:
        ...  # start Claude with run.env
        guarded = run.guard_called()
```

The one change to how parts talk to each other: `ClaudeRun` (what a flow hands to `run_step`)
gains the sign-in already decided. The review and the architecture review fill it in, so Claude
Code is asked once.

## Approaches

| Approach | For | Against |
|---|---|---|
| **A. Template method.** A base class fixes the order, each flow fills in the gaps | The order cannot be changed by mistake. A familiar pattern | Only two variants. You read a base class and a subclass to follow one run. A new flow can skip it just as easily by not subclassing |
| **B. A shared function** (a `with` block) | Small. Each flow still reads top to bottom. No inheritance | A new third flow could skip it |
| **C. A pipeline of steps**, a list run in order, like the gates | Steps can be added without touching the flows | The steps need each other's results, so they would share one growing object. Harder to follow and to type-check |
| **D. Do nothing** | No risk of breaking working runs | The same change keeps being written twice |

## The choice

**B, the shared function.** You asked for the template method, and asked me to say honestly if a
plain function wins. It does: a template pays off when many variants share a long fixed order. Here
two flows share about four lines of order and differ in everything around it. What makes those four
lines worth having once is that they are a safety rule: no team run without the locked-down
environment, the plugin and the guard.

What you give up: nothing forces a future flow to use the function. A test can cover the likely
slip: no flow imports `team_env` directly.

D is defensible too. The gain today is small, and the table below shows that none of the open
issues clearly needs it. If you would rather not touch working runs for that, choose D.

## Design

| Part | Its one job |
|---|---|
| `services/prepared_run.py` (new) | the order of preparing a Claude run, and the guard check |
| `run_step`, `interactive_step` | what differs: starting Claude, recording, reporting |
| `core/claude_sign_in.py` | sign-in decisions (unchanged) |
| `services/team_env.py` | the locked-down environment (unchanged) |

- **One responsibility:** preparing is separate from recording and reporting.
- **No repeats:** the order is written once.
- **Open to extension:** a new rule about the environment or the plugin is added in one place. A
  new flow calls the function and keeps its own launch and record. It does not cover the command
  line, which each flow still builds.

## What could break this design

Read against the open 0.3.0 and 0.4.0 issues. "Likely" is my judgement.

| Change | What it needs | Does the design cope? |
|---|---|---|
| #223 stop when a ticket gets expensive (likely) | adding up what the ticket has cost before a run | Not helped. It belongs with the gates in `run_step`, which already read the run records |
| #221 run the team's code in a box (likely) | mostly the workflows; on a computer perhaps the launch | Partly at most. The launch and command line stay in each flow |
| #237 show what blocked or slowed a run (likely) | reading the output after launch | Not helped. It belongs with each flow's record |
| #230 QA uses the app in a browser (likely) | probably extra command flags for one role, as team runs allow only listed tool servers | Not helped. The command line is built in each flow |
| #238 and #136 evaluations (possible) | running Claude without a pull request | Yes. The function needs a project, not a pull request. `run_step` does need one |
| #212 and #56 new AI roles (likely) | new steps | No change. They go through `run_step` |
| Another model than Claude (possible, no issue) | another command, another output, another guard | **No.** The launch, the reading of results and the guard are Claude Code's. This needs its own design. I accept the risk rather than build for it |
| Another Git host (possible, no issue) | another GitHub client | Not affected |

#218 (test runs can read your keys) is about test runs, not Claude runs, so it is outside this plan.

## Files, tests and promises

Files: add `services/prepared_run.py`; change `run_step.py`, `interactive_step.py`, `review.py`,
`architecture_review.py` (pass the sign-in on); `docs/system/architecture.md` and
`technical-design.md`.

Promises:

1. Messages, records, exit codes and what Claude receives stay as they are.
2. One run asks for the sign-in once.
3. Only the shared function builds a Claude run's environment.

Tests:

- Promise 1: the existing tests pass without a change to what they expect.
- Promise 2: for the review and the architecture review, the stand-in sign-in check is called once.
  Fails first.
- Promise 3: a test that `run_step` and `interactive_step` do not import `team_env`. Fails first.
- New tests for the shared function: a plugin failure starts no Claude, and the temporary folders
  are removed when Claude raises an error.

Risks: the two flows stop at slightly different moments today. A moved line could change which
message you see first. Promise 1's tests cover the order only where they assert it.
