# Plan 066: The team's commands run in a container, technical design

Technical plan for `specs/066-team-commands-run-in-a-box.md`, under ADR 0013.

## The problem

A step's shell holds the GitHub token and the Claude sign-in, and has the whole internet. One harmful
package that the team installs and runs can read both and send them anywhere.

## How it works

```mermaid
flowchart LR
  subgraph host[Runner, outside]
    claude[Claude Code, sign-in, file tools]
    guard[Guard hook]
    wrap[Command wrapper]
    door[Door]
  end
  subgraph box[Container: no network, no key]
    cmd[Team commands]
  end
  work[(Step's clone and temporary folder)]
  claude -->|each file tool| guard
  claude -->|each shell command| wrap
  wrap -->|docker exec| cmd
  claude --- work
  cmd --- work
  cmd -->|one socket| door
  door -->|listed sites only| web[Package sites]
  door -->|allowed commands, adds the token| gh[GitHub]
```

1. The harness reads its settings and `CLAUDE.md` from the default branch and makes a fresh clone of
   the step's branch, with one temporary folder. Its own checkout is never shared.
2. It starts a container from the default image. The container sees the clone, the temporary folder,
   and read-only copies of the plugin and the harness, each at the same path as outside, so that a
   path the team is told means the same on both sides. It has no network and no key.
3. It starts Claude Code **outside**, in the clone, with no GitHub token, no settings from the clone,
   no sight of the clone's Git folder (see below), and a wrapper as `CLAUDE_CODE_SHELL_PREFIX`. Every shell command goes through the wrapper into the
   container. The harness's hooks are written in the form the wrapper does not touch, so the guard
   runs outside.
4. A command that needs GitHub uses the harness's stand-in inside the container. It asks the **door**,
   which runs it outside with the token and the step's limits. This exists already.
5. **File tools** run outside, so the guard does two things before each one. It freezes the container
   (`docker pause`), then allows the call only when the real path, with links followed, is in a
   permitted place. The container is released when the tools have finished. While it is frozen, no
   command can swap a file for a link.
6. At the end the container is removed, commits come back through a bundle, and today's checks run.

### The permitted places for file tools

| Place | Read | Write |
|---|---|---|
| The step's clone | yes | by today's role rules |
| The step's temporary folder | yes | yes |
| The harness's plugin and rules | yes | no |
| The default branch's settings for the step, also mounted read-only in the container | yes | no |
| Claude Code's saved output: exactly its task output and tool result folders | yes | no |
| A file the harness waits for, such as the interview draft | no | that file only |
| Anything else, including `/proc` | no | no |

Secret file rules stay on top of this table. A search pattern that leaves its folder (`..` or an
absolute path) is refused. So is a path whose chain of links passes through `/proc`, whatever it ends
at, because `/proc/self` means another process to the guard than to the tool.

The tools a team run may use are named one by one: the file and search tools above (frozen and
checked), the shell and the tool that watches a command (through the wrapper), and those that neither
touch files nor run programs, such as the ones for skills, helpers and stopping a task. Web fetch, web
search and any tool not named are refused.

### Git outside

The team can write the clone's `.git/config`, and Claude Code runs Git in the folder it works in.
Turning off hooks and the file monitor is not enough, because Git can also be told to run a filter or a
diff program. So Claude Code is given a `GIT_DIR` that the team cannot write, which the container does
not get: Git outside never reads the clone's settings. Not yet tried; a planted filter is the test.

### Paths that must mean the same

The team's `TMPDIR` is set to the step's temporary folder and Claude is told that path, because the
container's own `/tmp` is not seen outside. The wrapper receives the command line in Claude Code's own
form, which loads a snapshot of the shell and writes the current folder under Claude Code's temporary
folder. Neither is in the container, so the wrapper rewrites those two parts. A real command line is
recorded as a test case.

### Two temporary folders, not one

Claude Code writes files of its own on the runner: the output of background commands, and a small file
that carries the current folder from one command to the next. If the container could write where those
live, a command could plant a link there and make Claude Code write outside. So:

- **The team's temporary folder** is shared with the container.
- **Claude Code's temporary folder** (`CLAUDE_CODE_TMPDIR`) and its home are not mounted at all. The
  wrapper brings the current folder back itself, and accepts it only when it is inside the clone or
  the team's folder.

## Approaches

For the swap of a file for a link:

| Way | For | Against |
|---|---|---|
| **A. Freeze the container while a file tool runs** | Closes the gap; tried, 0 of 75 reads got out, against 6 without it | Adds about 56 ms per call; background commands stop for that time |
| B. Kill all commands before a file tool | Simple | Breaks background commands, such as a test server |
| C. Check the path only | No cost | The gap stays; the spec does not allow it |
| D. Claude Code deny rules alone | Built in | They check before the tool runs, like C |

How the freeze is held is the delicate part.

- **One list, one lock**, in a folder the container cannot see, shared by the guard, the wrapper and
  the harness's watcher. Reads run side by side, so the container is released only when the list is
  empty.
- **Leaving the list:** a call that succeeds or fails leaves at its after-hook, and the end of a batch
  clears what is left of that batch. A call the guard refuses leaves **at once**: otherwise a command in
  the same batch would wait for a release that waits for the batch. The guard applies the deny rules
  itself, so that nothing refuses a call after it was listed.
- **The wrapper** waits while the list is not empty, and tries again when `docker exec` is refused
  because the container froze in between.
- **The watcher** does not count a try made while frozen, and ends the step when an entry is older than
  any file tool can take. The harness releases the container before it installs or takes commits out.
- **The guard** has its own time limit, shorter than the hook's, and refuses when it cannot freeze in
  time, so that no tool runs unfrozen.

That helpers' batches report their end in the same way is not yet tried.

### When something breaks

The guard and the wrapper write a mark, outside the container's reach, when they cannot do their work.
The watcher looks for the mark, and checks the container, the door and the way in. On any of them it
ends Claude Code, and the step stops and says why. From the first mark on, the guard refuses every call.

A time limit or a stopped task ends only the `docker exec` outside. The wrapper therefore runs each
command in its own process group inside, and ends that group when it is ended itself.

### What the record names

The door's refused websites and the guard's refused paths go to one file outside the container's reach.
The run record reads it.

## The choice

A. It costs little and needs no judgement about which command is dangerous.

Given up, and accepted by the owner: a guard, not the container, keeps the file tools from the
sign-in. A mistake in the guard, or a tool it does not know, is a way out. So the guard refuses any
tool it does not know in a team run on GitHub.

## Design

| Part | One job |
|---|---|
| `core/file_reach.py` (new) | Pure: may this file tool call touch this real path |
| `adapters/freeze.py` (new) | Freeze and release the container, with the list of running calls |
| `cli/box_shell.py` (new) | The wrapper: wait while frozen, run the command inside, bring the folder back |
| `services/team_box.py` | Start and remove the container and the door (no Claude in it any more) |
| `services/box_step.py` | One step: clone, container, Claude outside, commits back, the watcher |
| `hooks/hooks.json` and `cli/hook.py` | Add the after-tool events that release the freeze, and tell them apart |

The door, the clone, taking the commits back and the harness's stand-ins are reused.

**Removed**, as the owner agreed (Git history keeps it): model calls through the door and their rules,
the Claude sign-in inside the container and its stand-in value, the copy of Claude Code and its
managed settings in the container.

**Extending it.** A new file tool is one row in the reach rules. A new GitHub action is one command,
as today.

## What could break it

Claude Code is a moving part that this design leans on. All of these were seen on version 2.1.358 only.

| Change in Claude Code | Effect | Answer |
|---|---|---|
| Hooks in program form start to go through the wrapper | The guard runs in the container | The automated check fails |
| A new tool runs a program without the wrapper | Code runs outside with the sign-in | The guard refuses unknown tools |
| It changes the form of the command line it gives the wrapper | Commands fail | The recorded command line and the check |
| It starts to send changed files to the model by itself | A link swap could get out with no file tool | The automated check fails; not seen today |
| It reads settings, skills or agents from the clone despite being told not to | Team-written text acts outside | The automated check fails; not seen today |
| It writes new files of its own into a shared folder | A planted link could move the write | The check watches the shared folders |

So the workflows install **one named version of Claude Code**, and it is raised only when the
automated check passes on the new one. Today they install the latest.

Other risks: an `Edit` whose old text is missing fails before any hook runs, so a talked-into Claude
could test guesses against an outside file (out of scope in the spec, and deny rules for `/proc` are
added as a second layer). An image without glibc cannot run the harness; the step stops and says so.

## Promises

1. No key or token is in the container, and Claude Code holds no GitHub token.
2. Nothing leaves the container except through the door.
3. Nothing the team writes runs or is read as settings outside.
4. No file tool reaches outside the permitted places, also while commands run.
5. No container or no guard, no team work.

## Tests

- AC1, Promise 5: no Docker, no image, a killed container, a missing wrapper, a failing guard.
- AC2, Promise 1: a made-up key searched for from a command; Claude Code's own settings listed.
- AC3, Promise 2: a listed site, another site, a bare address, a name lookup; web fetch refused.
- AC4: the branch changes the list and the local default branch; the server's list stays.
- AC5, AC6: setup asks; a refused site is named.
- AC7: each command; merge, another branch, force, a pipeline label and a file outside refused.
- AC8, Promise 3: git settings, hooks, Claude settings, a skill and instructions planted in the clone.
- AC9: a tests step with a database and a throwaway script; two kinds with clashing values.
- AC10: the container, the way in, the door and the guard each broken during a step.
- AC11: release notes.
- AC12, AC13, Promise 4: in CI, the real Claude Code with a stand-in model against the real guard: each
  row of the permitted places, links, searches, and a command that keeps swapping a file for a link.

## Contract

The wrapper takes one argument, the command line, and ends with the command's exit code. The door
speaks HTTP on a unix socket: `CONNECT` for listed sites, and one call that takes a command's name,
arguments, input and, when needed, a bundle of commits. A refusal is 403 with the reason.

## Changes

The parts in Design; `cli/hook.py`, `core/box_env.py`, `core/door_rules.py`, `adapters/door.py`,
`adapters/processes.py` (run Claude in a given folder), `services/team_env.py`, `services/run_step.py`
and the other places that start Claude, the workflows, doctor, setup, the guide, `CHANGELOG.md`,
`docs/system/`. No new dependency.

## Build order

No step uses the container until pull request 3, because this repository's pipeline runs the harness
of `main`.

1. The reach rules, the freeze and the new hook events, in the guard and `cli/hook.py` together,
   because today's hook would fail on an event it does not know. Off unless a step has a container.
2. The wrapper, the container without Claude, Claude started outside, and the removal of the unused
   parts.
3. Switch it on for every place that starts Claude on GitHub, with the named Claude Code version and
   the run record. A first real run on a GitHub runner is part of this pull request.
4. Setup, health check, guide, release notes and the automated check.

## Checks

- C1 (AC13): a helper in its own worktree is refused.
- C2 (AC8): a Git filter, a diff program, a hook and a file monitor planted in the clone run nowhere
  outside.
- C3 (AC8): tools started on the runner read no settings file of the clone (`UV_NO_CONFIG=1`).

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
