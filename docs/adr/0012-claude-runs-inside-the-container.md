# 0012: On GitHub, all of Claude runs inside the container

- **Status:** superseded by 0013
- **Date:** 2026-12-25
- **Supersedes:** none
- **Amends:** 0011

## Context

ADR 0011 left part 2 (the team's commands) open and named `CLAUDE_CODE_SHELL_PREFIX` as the
candidate. Trials on a GitHub runner on 2026-12-25, with a stand-in model, showed that commands can
be sent into a container that way. They also showed what is left outside: Claude's file tools, the
harness's git, settings files and some hooks all still read a folder the container can write, and in
an earlier trial git outside ran a hook the container had written. The same day, Claude Code ran
inside a container with no network and reached the stand-in through a proxy that added the key.

## Options considered

1. Only the commands run in the container. Claude and its sign-in stay as they are. Each path from
   the shared folder back to the host needs its own guard.
2. All of Claude runs in the container, and one program outside adds the keys and checks what
   leaves. Nothing the team writes is run outside. Needs that the Claude sign-in can be added
   outside, which is not yet tried with a real one.

## Decision

Option 2, chosen by the owner on 2026-12-25. Before it is built, one trial with a real sign-in must
work. If it does not, this record is superseded and option 1 is used.

- The container has no network and no key. The only way out is a socket to a program of the
  harness, which passes on model calls with the sign-in added, connects to listed websites, and
  runs harness commands. It forwards no other GitHub or git traffic.
- The team works in a clone of its own. The harness takes commits out as a git bundle and never
  works in that clone.
- ADR 0011's list is changed in two places: the test run's install result stays in a folder of that
  check, not in the container's own storage; and the copy a test run gets becomes a new repository
  with one commit.

## Consequences

- A broken container means no Claude, so a team run fails closed.
- The guard runs beside the code it guards. It helps an honest team; the container and the socket
  are the protection.
- A harmful program in the container can use Claude until the step ends and spend the owner's
  allowance.
- Skills and agents change from `gh` to harness commands.
- The image must be able to run Claude Code.
