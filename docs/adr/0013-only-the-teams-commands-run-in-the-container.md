# 0013: On GitHub, only the team's commands run inside the container

- **Status:** proposed
- **Date:** 2026-12-29
- **Supersedes:** 0012
- **Amends:** 0011

## Context

ADR 0012 put all of Claude inside the container, with a proxy outside that adds the Claude sign-in
to its calls. The trial with a real sign-in passed. Before the switch-on, one question stayed open:
Anthropic's [legal and compliance page](https://code.claude.com/docs/en/legal-and-compliance), read
on 2026-12-26, says developers may not intermediate subscription tokens. Whether a proxy on the
owner's own runner counts is not known. The owner will ask later (issue #299) and chose not to wait
(2026-12-29).

## Options considered

1. Only the team's commands run in the container (part 2 of ADR 0011, as first written). Claude Code
   signs in as it does today, so the question does not arise. Claude's file tools stay outside,
   beside the sign-in, and only the guard limits them.
2. All of Claude in the container (ADR 0012). The container protects the sign-in from every tool.
   Waits for Anthropic's answer, which may be no for a subscription.

## Decision

Option 1.

- Each shell command of a team member is sent into the container through
  `CLAUDE_CODE_SHELL_PREFIX`, which puts a
  [wrapper around Bash tool calls, hooks in shell form and stdio tool
  servers](https://code.claude.com/docs/en/corporate-launcher). The harness's own hooks run outside:
  they are in exec form, which the trial of 2026-12-25 found the wrapper does not touch. The wrapper
  lets no other command run outside. Tools that run a program in another way are sent through it or
  refused.
- The team works in a clone of its own, which Claude Code's file tools and the container share. The
  harness takes commits out as a git bundle and runs no git, hook or setting from that clone. Claude
  Code takes no settings, hooks or instructions from it.
- Claude Code is not given the agent App's token. The harness keeps it for the GitHub work it does.
- The container has no network and no key. Its only way out is a socket to a program of the harness,
  which connects to listed websites and runs harness commands. It no longer passes on model calls
  and holds no Claude sign-in.
- The guard refuses file and search tool calls outside the clone and the step's temporary folder,
  after following links. Today it allows writes anywhere in the system's temporary folder and does not
  check reads by place; both change.
- A command could swap a file for a link between the guard's check and the tool's use of it, and so
  make a tool outside read the sign-in or write a file the runner later runs. The plan must close
  this; pausing the container while a file tool runs is the candidate, not yet tried.
- When the wrapper or the container is broken, the guard must still run, and no command, file read or
  file change may go ahead. A trial on 2026-12-24 found that a missing wrapper also stopped a guard
  hook in shell form, and a file write it should have refused went ahead. Exec form avoids that; it
  must still be shown with the real guard before the switch-on.

## Consequences

- A harmful script or library that the team runs finds no key and reaches only listed websites.
- A Claude that is talked into misusing its own file tools is stopped by the guard only. The owner
  accepted this (2026-12-29).
- A harmful program in the container can no longer use the owner's Claude allowance.
- The container image no longer has to run Claude Code.
- The code built for ADR 0012 that starts Claude in the container stays unused. The plan says what
  is kept and what is removed.
- Not yet tried: GitHub work and the real hooks with the wrapper on a GitHub runner. Background
  commands, exit codes and time limits worked in the trial of 2026-12-25. If one cannot be made to work, this record is superseded.
