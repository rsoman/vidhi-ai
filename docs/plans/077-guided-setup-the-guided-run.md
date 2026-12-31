# Plan 077: The guided run, technical design

Technical plan for `specs/077-guided-setup-the-guided-run.md`.

## The problem

Setup is a long guide and one command, `harness-init`, that does only the files and the GitHub
settings. Example: an owner creates the agent App, forgets to set `VIDHI_AGENT_APP_ID` on their
computer, and finds out when the first team run fails.

A second problem comes with `/vidhi:init`: inside Claude Code a command cannot wait for the owner to
type. So the terminal's question-and-answer loop of `harness-init` cannot be used there.

## How it works

The guided setup is an ordered list of **setup steps**. Each step can look at the real world (this
computer, the project, GitHub) and say which of these it is:

| State | Meaning | What happens |
|---|---|---|
| done | nothing to do | shown as done, skipped |
| can do | the harness can make the change | shown, made only on a yes, then checked again |
| needs answers | a change that needs choices first, such as the stack | questions with suggestions |
| owner | only the owner can do it | the exact command or page, then checked again |
| left | cannot be finished yet, or nothing can check it | listed at the end, the run goes on |

One rule drives everything: **the current step is the first one that is not done and not left.** No
progress is saved, so a stopped run, a second computer and a second way of starting it all work the
same way.

```mermaid
flowchart TD
    W[walk the steps in order] --> C{look at the next step}
    C -- done or left --> W
    C -- anything else --> S[current step]
    S --> T[terminal: ask, apply, check, go on]
    S --> K[chat: print the step and end]
    K --> A[Claude asks the owner]
    A --> D[run again with the yes and the answers]
    D --> W
```

- **In a terminal**, `vidhi init` loops: show the current step, ask, apply, look again.
- **In Claude Code**, `/vidhi:init` calls the same program once per step. It prints the current step
  and ends, with a short code made from what it showed. Claude shows it, asks the owner, and calls it
  again with the step's name, that code, the yes and any answers. The program applies only if that
  step is still the current one and would still show the same thing.

The steps of part 1, in order:

| # | Step | Kind in part 1 | Later |
|---|---|---|---|
| 1 | Tools: Git, GitHub's tool, Claude Code, `uv` | owner | |
| 2 | Sign-ins to GitHub and Claude | owner (started in a terminal) | |
| 3 | The `vidhi` command | can do | |
| 4 | A repository on GitHub | owner | 078 does it |
| 5 | Agent App: create it, then give the key file path, App ID and approver | needs answers | 079 fills them |
| 6 | Agent App installed on the repository, checked with that key | owner | 079 opens the page |
| 7 | Project files, then test images, install commands and package sites | needs answers | |
| 8 | GitHub settings: every change listed in one step with one yes, the App ID variable included | can do | |
| 9 | Secrets | owner | #324 adds a check that they work |
| 10 | Setup pull request | owner | 078 does it |

The App's name is read from GitHub with the key of step 5, so the owner is not asked for it. The App
ID variable on GitHub is set by hand today; step 8 sets it, because the health check needs it.

Left at the end, when it applies: the project's own test check, the weekly metrics key, and the
Actions policy of a public repository. Two more cases are left, not stuck: a branch rule GitHub
refuses because of the plan (a private repository on a free plan, which spec 078 then handles), and a
test image the owner answers `none` to or whose digest cannot be looked up.

The one line (AC9) is a small script in the repository, `install.ps1` or `install.sh`, fetched at a
release tag. It installs `uv`, writes a small `vidhi` program file beside `uv`, and runs
`vidhi init`. It fetches the harness as a release archive, so Git is not needed to start. The file
runs the version in `VIDHI_VERSION` when it is set, as the guide's way of moving a computer expects,
else the version it was installed from.

## Approaches

**A. One list of steps, two ways to drive it (chosen).**
- You get: both ways do the same steps by construction, and every step has its own check and yes.
- It adds: a step interface, a chat mode of the command and one skill.
- What can go wrong: Claude passes a yes the owner did not give. Claude Code's permission prompt for
  the command is the second check, unless the owner has turned prompts off.
- Wrong when: setup only ever runs in a terminal.

**B. The skill describes the steps in words and Claude runs `gh` and `harness-init` itself.**
- You get: almost no new code.
- It adds: a second copy of the step list, in prose.
- What can go wrong: the two drift apart, and Claude decides what "done" means. No test can prove
  that both ways do the same.
- Wrong when: the two ways must give the same result, which AC1 asks.

**C. Claude asks every question first, then runs `harness-init` once with flags.**
- You get: the least code, on what exists today.
- It adds: flags for the new steps.
- What can go wrong: a step is not checked before the next starts, and the owner says yes to changes
  before seeing today's values.
- Wrong when: each step needs its own check and yes, which AC3 and AC5 ask.

**For the `vidhi` command:** today it is a shell function in the owner's profile. On Windows the
profile does not load while script running is restricted, which is inferred from PowerShell's
default settings and not yet tried. A program file on the PATH has no such limit and needs no profile
edit, so the script writes a file. An existing function keeps working and takes precedence.

## The choice

A, with a program file for `vidhi`. It costs more code than C, and in Claude Code each step is one
more command and one more round of the owner's Claude usage.

## Design

- **Step** (core, pure): a name, a title, and what looking at the world found: one of the five
  states, with the text to show and the questions to ask. The walk over steps is pure too.
- **Step groups** (services): computer, project, GitHub. Each step reuses what exists: `plan_files`,
  `write_files`, `planned_changes`, `apply`, `check_project`, `github_checks`.
- **Test images** need a change first. Today `ImageSetup` is one conversation in which later
  questions depend on earlier writes, so it cannot run one call at a time. What it proposes and
  writes moves to a service; `harness-init` keeps the conversation and uses that service, as does
  the guided step. Nothing is copied.
- **The plugin's hook** refuses every `/vidhi:` command without a team role except `/vidhi:run`.
  `/vidhi:init` joins that short list of the owner's own commands.
- **This computer** (one new adapter): find a tool and its version, read and write a user variable,
  write the `vidhi` file. It reads the stored value, not the running program's environment, so a
  variable just set counts as set without a restart.
- **Operations** (service): `status(answers)` says what is done, what is left and the step to deal
  with now, or the summary. `apply(step, code, answers)` makes that step if it is still what was
  shown, and returns the new status. `run_command(step, answers)` runs the command of the current
  step in the owner's terminal. Every rule about what may happen and what comes next is here.
- **Command** (`init`): works like a controller. The terminal is a small loop over the three
  operations and the chat is one call of them for each turn. It only reads input and shows results,
  and it imports no adapter (ADR 0014).
- **Skill** `skills/init`: how Claude calls the command, asks the owner and never answers for them.
  It also says never to run a command that prints a key or token.

A new step is one more entry in the list. Specs 078 and 079 swap an "owner" step for a "can do" step
without touching the drivers.

## What could break it

| Change | What breaks | How likely, from | Handled |
|---|---|---|---|
| `vidhi next` needs the same view of the project | a second list of steps | certain, issue #347 | yes, the list and the walk have no printing and no asking |
| A step needs more than a yes and short answers, such as a browser round trip | the chat driver | certain, spec 079 | partly: a step may run long and report back; 079's plan checks it |
| Claude Code changes how a skill runs commands or asks | the chat driver | possible | only the skill and one driver change |
| Every chat call looks at all earlier steps again | many GitHub requests | likely, issue #264 | accepted: reads only, about 10 steps; #264 spaces them |
| A tool changes what its version command prints | step 1 reports it missing | unlikely | the version is read in one place |

## Promises

1. The terminal and Claude Code take their steps from one list in one order.
2. No progress record is written; every run looks at the computer, the project and GitHub again.
3. In chat mode a change is made only for the step that is current, only with a yes passed in, and
   only when it still is what was shown.
4. A no to a change stops the run, says what was done and how to go on by hand.
5. No command the guided setup runs prints a key or token, and no question asks for one.
6. The one line works on a computer without Git.
7. `harness-init` works as before.
8. `docs/setup-guide.md`, `docs/system/`, the product rows and the CHANGELOG change with the code.

## Changes

First PR (AC1 in the terminal, AC2 to AC8, AC10, AC12): `core/guided_setup.py`,
`services/guided_setup/` (walk and step groups), `adapters/computer.py`, `cli/guided_setup.py`, and
the `init` entry in `pyproject.toml`. The parts of `cli/setup.py` and `cli/setup_images.py` that
change GitHub and the settings move to services. The App check in `config/wiring.py` takes the stored
values instead of reading the running program's environment.

Second PR (AC1 in Claude Code, AC9, AC11): the chat driver, `skills/init`, `cli/hook.py`,
`install.ps1`, `install.sh`, release stamping of their version, and the guide.

No new dependency and no new architecture decision. The layers of ADR 0006 hold, and the new adapter
is added to `docs/system/architecture.md`.

## Reading of the spec

- AC2: later steps read the project's files from the folder. When they are only on GitHub, in the
  default branch or an open setup pull request, the step does not write them again: it tells the owner
  to check that branch out.
- AC9 and AC6: inside Claude Code the plugin itself needs `uv` to start, so there `uv` cannot be
  reported by the guided setup. The guide installs `uv` before the plugin, and installs the plugin
  from the release tag, so both ways run the same version.
- AC3 and AC5: a no is the owner stopping. `harness-init` still lets single changes be skipped.
- AC5: the metrics key is "left", like the project's own test check, because merging works without it.
- AC6: the oldest versions accepted are those the setup guide names. Install commands use `winget` on
  Windows and `brew` on macOS; on Linux the official install page is named.
- AC7: in chat mode the sign-in command is shown, not run, because it waits for typing.

## Tests

- AC1, Promise 1: the terminal and chat drivers, given the same fake world and answers, make the same
  calls in the same order. The hook lets the owner's `/vidhi:init` through and refuses it to a team
  member.
- AC2, Promise 2: a run stopped after the files and run again; a second folder with an open setup pull
  request; a project naming another version; no file is written that records progress.
- AC3, Promise 3: each kind of change with and without a yes; a yes for a step that is not current,
  and for one whose shown change differs since.
- AC4: each owner step shows its command or page and goes on only when the check passes.
- AC5, Promise 4: a failing check holds the run; a left step does not; a no stops it.
- AC6: each tool missing and too old, on each system.
- AC7: signed out of GitHub and of Claude, in terminal and chat.
- AC8, Promise 5: every command the run can start is checked against a list of commands that print a
  key or token; no question key names one; subscription and API key both.
- AC9, Promise 6: both scripts run in CI on Linux and Windows with a PATH without Git, against a local
  archive. A clean computer is checked by hand on Windows.
- AC10: the closing summary for existing code and for a new project.
- AC11, Promise 8: the guide's first step, checked as the other guide tests do.
- AC12: stopping mid-run prints what was done and no error trace.
- Promise 7: the existing `harness-init` tests stay unchanged and pass.

## Non-behavioural criteria

- [ ] Lint, format, types, import rules and tests pass in CI.
- [ ] At least 80% of changed lines covered.
