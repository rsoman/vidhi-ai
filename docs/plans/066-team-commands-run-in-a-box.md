# Plan 066: The team's commands run in a container, technical design

Plan for `specs/066-team-commands-run-in-a-box.md`.

All of Claude runs inside the container, not only its commands (owner, 2026-12-25). The spec said Claude stays outside, so a spec change goes first.

## The problem

The team's shell holds the GitHub token and the Claude sign-in and has the whole internet. One
harmful script or library can send both away.

## How it works

```mermaid
flowchart LR
  subgraph box[Box: no network, no key]
    claude[Claude Code, guard, team commands]
    work[(Work folder: a fresh clone)]
    claude --- work
  end
  subgraph harness[Harness, outside]
    door[Door]
  end
  claude -->|one socket| door
  door -->|adds the Claude sign-in| model[Claude]
  door -->|listed sites only| web[Package sites]
  door -->|allowed requests, adds the token| gh[GitHub]
```

1. The harness reads its settings from the default branch, then makes a fresh clone of the step's
   branch. Its own checkout is never shared. For the `update` step the harness starts the merge of the default branch now, while nothing has touched the clone, and notes the conflicted files as it does today.
2. It starts a box from the default image with that folder, one temporary folder, and, read-only and outside that folder: Claude Code, the plugin, a copy of the harness with its own Python (built and mounted at the same path, so its links hold), the plugin's data folder with its hook program already built, and the default branch's settings. A variable tells the guard to read settings from there. Claude is told to read no settings of the clone, which also leaves out its `CLAUDE.md`, so the harness passes the default branch's `CLAUDE.md` as added instructions. Nothing is mounted over files of the clone, so git in the box sees an ordinary clone. The box has no network and no key.
   Services join as in plan 065.
3. Claude runs inside, so its file tools, commands, hooks and git run there. A small stand-in for `uvx` runs the prepared harness, so skills need no download. The hooks use a program that is normally built at the start of a session with a download; the harness builds it beforehand, at the same path it has in the box. There is no `gh`.
4. The only way out is one socket to the **door**, a program of the harness outside the box. A small forwarder in the box gives a local address for it: `ANTHROPIC_BASE_URL`, `HTTPS_PROXY` and `HTTP_PROXY` point there, and `NO_PROXY` holds `localhost` for the services. The door does three things and
   refuses the rest:
   - **Model calls.** Only the message and token-count calls, only the request fields and kinds of content Claude Code uses (a list, from the trial), and only tools that run on Claude's side of the box. So server tools such as web fetch and web search, MCP servers and pictures or files given by address are all refused. It adds the sign-in.
   - **Listed sites.**
   - **Harness commands** that need the token. The command's name, arguments and the contents of its input go to the door, and the harness runs it outside, with the step's role set. No raw GitHub or git traffic is forwarded. Commands that only read files (rules, spec check, page criteria, file list) run inside the box, so they see the team's uncommitted files.

   **The door never opens a file by a name from the box.** The box sends contents. A file the harness reads after the run, such as the interview draft, is read only when it is an ordinary file, not a link anywhere on its path, within a size limit.
5. What the team needs from GitHub becomes harness commands: read (GET paths of this repository
   only), comment, edit its own comment, push, open a pull request, edit its text, labels, mark
   ready, findings, questions, issues. A push sends a git bundle made in the box; the harness
   pushes it without force, never to the default branch, to the step's branch: the pull request's
   branch, or, in a step with no pull request yet (spec, bug reproduction), one branch that did not
   exist when the step started, or the one an earlier run of the same issue left. The harness notes
   that branch, because it no longer sees it in its own checkout. The skills that call `gh api` change to these.
6. A command that reads the code, such as adding findings or a fix proof, sends a bundle with it. The harness fetches the commits into its own checkout and runs the command there. It never uses the box's folder as a working folder, because a git setting in that folder could run a program.
7. At the end the box is removed. The harness takes the last commits from a bundle into its own
   checkout, then runs today's after-step checks. Changes that were never committed are dropped.

## Approaches

| Way | For | Against |
|---|---|---|
| **A. Commands only in the box** (the spec today) | Claude and the sign-in are untouched | The file tools, host git, settings files and hooks all read a folder the box can write. Each needs its own guard, and one miss runs the team's code outside |
| **B. All of Claude in the box** | Nothing the team writes is ever run or read as settings outside. Broken box means no Claude, so it fails closed with no extra code | Needs the door to add the Claude sign-in: not yet tried with a real one. The guard runs beside the code it guards |
| A second GitHub job | Strong split | Cuts a step in two; the team tests while it writes |

What was tried on a GitHub runner, with a stand-in model:

- A: commands work through `CLAUDE_CODE_SHELL_PREFIX`. Two traps: `cd` is lost unless Claude's
  temporary folder is shared, and hooks written as a shell line go through the wrapper while the
  harness's hooks (program plus arguments) run outside.
- A, earlier cloud trial: git on the host ran a hook the container had written.
- B: Claude ran in a box with no network and reached the stand-in through a proxy that added the
  key. Not tried: a real sign-in, the plugin, `gh` or `git push` through the door.

## The choice

B, if one trial with the owner's real sign-in works. It removes the whole kind of problem instead
of each case. Given up: the guard is no longer protected from the code it sits beside. It becomes
a help to an honest team; the box and the door are the protection. A harmful script could also use
the model through the door until the step ends, spending the owner's quota.

If the real sign-in does not work through the door, fall back to A.

The guard cannot be removed by writing files in the box: its program and settings are read-only, Claude is told to read no other settings, and a hook that fails blocks the call. The harness ends the step on
the first such failure in the transcript. Code in the box runs as the same user as Claude, so this
is not a protection against that code.

## Design

| Part | One job |
|---|---|
| `core/door_rules.py` | Pure: is this model request, site or command allowed |
| `adapters/door.py` | Listens on the socket, asks the rules, forwards or runs, records refusals |
| `adapters/docker.py` | Starts and removes the box (shared with plans 063 and 065) |
| `adapters/boxed_claude.py` | Starts Claude in the box; same shape as today's `Claude` call |
| `services/team_box.py` | One step: clone, box, run, bundle, checks |
| `core/project.py` | `[network] allowed = [...]` |

The harness starts Claude in several places (team steps, walkthrough, interview, onboarding, review, architecture review and the plugin check). Each is given the boxed `Claude` call, chosen in `config/wiring.py`, and a test fails when a place on GitHub reaches the plain one. One place decides what may leave: the door.

Before a step starts, the harness stops when two kinds of test give one name different values, or
when the project names no default image.

A computer run does not use the box (spec).

## What could break it

| Change | Effect | Answer |
|---|---|---|
| Claude Code needs another host to start or sign in | The step fails | The door names the refused host; add it to the harness's own list |
| Anthropic refuses a sign-in added by a proxy, or forbids it | B stops working | **Unverified.** Prove it first; A is the fallback |
| A new step needs something new from GitHub | It is not possible | Named in the run record; one command added |
| A second Git host | The commands that reach GitHub do not fit | Only they change, not the door |
| An image with no glibc | Claude Code cannot run in it | Stop before work and say so |

## Promises

1. No key is inside the box.
2. Nothing leaves the box except through the door, and the door refuses what is not listed.
3. Nothing the team writes runs or is read as settings outside the box.
4. No box, no team run.

## Tests

- AC1, AC10, Promise 4: no Docker, a killed box, a stopped door, a guard made to fail.
- AC2, Promise 1: a made-up key searched for from a command (also AC12).
- AC3, Promise 2: listed site, other site, bare address, name lookup.
- AC4: the branch and the local default branch are changed; the list stays.
- AC5, AC6: setup asks; a refused site is named.
- AC7: each command; a path instead of contents; a linked draft file; merge, other branch, force, pipeline label and a file outside the folders refused.
- AC3: a model request with a web fetch tool, an MCP server and a picture by address is refused.
- AC1: a Node image and an empty site list still run the guard.
- AC8, Promise 3: a git hook, git setting and harness setting written in the box.
- AC9: a tests step with a database and a throwaway script; two kinds with clashing values.
- AC11: release notes.

## Contract

The door speaks HTTP on a unix socket: the model calls as Claude Code sends them, `CONNECT` for
listed sites, and one call that takes a command's name, arguments, input and, for a push or a fix
proof, a bundle, and returns its output and exit code. A refusal is 403 with the reason.

## Changes

The files in Design, new commands in `cli/`, the skills and agent files, `services/run_step.py`,
the other places that start Claude (`services/review.py`, `architecture_review.py`, `ask_walkthrough.py`, `interview.py`, `onboarding.py`, `plugin_check.py`, `prepared_run.py`, and `cli/claude_run.py`, `cli/step.py`, `cli/review.py`), the workflows that run Claude, doctor,
setup, guide, `CHANGELOG.md`. A new ADR amends 0011 (parts 2 and 3, the shared install
folder, and the new repository in the copy). No new dependency expected.

## Build order

The box is not used by any step until the last pull request, because this repository's pipeline
runs the harness of `main`.

1. A throwaway trial: real sign-in, the plugin and hooks in the box, a harness command and a push
   through the door. Stop and report if it fails.
2. The door with its rules, not yet used.
3. The harness commands, and the skills changed to use them (they work without a box).
4. The box, with services; not yet switched on.
5. Switch it on, with setup, health check, guide and release notes.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
