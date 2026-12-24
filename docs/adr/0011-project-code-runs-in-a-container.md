# 0011: On GitHub, the project's code runs in a Docker container without keys

- **Status:** proposed
- **Date:** 2026-12-24
- **Supersedes:** none

## Context

A team run on GitHub holds two keys: the Claude sign-in and the agent App's token. Tests written by
an agent run beside them, on the same runner and as the same user. Read in the code on 2026-12-24:

- The red check (`services/red_check.py`) builds its environment with `minimal_env`, which passes
  both keys on, and keeps the real home folder.
- The check that a fix is proven (`services/fix_loop.py`, `check_regression`) passes no
  environment at all, so its test run inherits everything the harness has.
- The engineer, the lead engineer and QA run the project's code in their own shell, which needs
  the App's token for `gh`. `minimal_env` puts the Claude sign-in in the same run.
  `harness-ledger check`, which several steps call from that shell, runs tests too.

Removing the variables is not enough. In a Linux trial with a made-up value, a child process with an
empty environment still read the value from its parent through `/proc`. GitHub's hosted Linux
runners also have [passwordless sudo](https://docs.github.com/en/actions/reference/runners/github-hosted-runners).
The trial was not run on a GitHub runner; that it holds there is inferred.

The owner asked for full isolation in 0.3.0 (#218, #221), on GitHub only, with Docker, and with a
list of allowed websites (2026-12-24). vidhi-ai is public, so its standard runners are
[free](https://docs.github.com/en/billing/concepts/product-billing/github-actions). Tools must be
free.

## Options considered

1. A Docker container for the project's code. Separate processes, files and network on the same
   runner. Each project needs an image with its test tools.
2. A second GitHub job without secrets. The strongest split, and no new tool, but it cuts a step in
   two and does nothing for the tests the engineer runs itself.
3. Claude Code's sandbox. Built in and has a website list, but its makers say it
   [is not a security boundary](https://code.claude.com/docs/en/sandboxing), and it does not cover
   what the harness itself starts.
4. bubblewrap used directly. Light, Linux only, and every rule is ours to write and keep right.
5. Website blocking only ([Harden-Runner](https://github.com/step-security/harden-runner), free for
   public repositories; [GitHub's runner firewall](https://github.com/github-early-access/actions-native-egress-firewall),
   early access). Limits where data goes and leaves the keys readable.
6. Paid or hosted sandboxes. Ruled out by cost.

## Decision

Option 1. On GitHub, the project's code runs in a throwaway Docker container that holds no key. It
never runs outside one: with no Docker or no image, the step stops and says why. It is done in three
parts, and only the first is settled in detail here.

**The rule for every part:** the host never runs, and never reads as settings, anything the
container could write.

**Part 1, the tests the harness runs** (the red check and the fix check):

- No environment from the harness, an empty home folder, a user that is not root, no network, no
  extra privileges, no Docker socket, and limits on time, memory and processes.
- The container gets an export of the files made with `git archive`, with no `.git`, so it is not a
  worktree of the host's repository. The host's git hooks are off while the export is made.
- The test report is read only if it is a normal file of limited size, never through a link. The
  report and the printed output are untrusted text.
- What a project must install is fetched in an earlier container with no key. Its result stays in
  the container's own storage for that run. It is never run on the host or reused by another run.
- The image, the install command and the test commands are read from the default branch, so a pull
  request cannot change them. The image is named by its digest.

**Part 2, the code any team member runs itself.** The same container, with both keys left outside,
for every role that has a shell. The way in is not chosen. The candidate is
`CLAUDE_CODE_SHELL_PREFIX`, which puts a
[wrapper around every shell command](https://code.claude.com/docs/en/corporate-launcher) Claude
runs. A trial must show that the project's code cannot run outside the container while `gh`, `git`,
the harness's own hooks and `harness-ledger check` still work. A guard that only reads command text
does not count.

**Part 3, the list of allowed websites.** A team step reaches GitHub, Anthropic and the package
sources the project names, and nothing else. That covers the install container of part 1; until
then it has an open network. How the list is enforced, so that code with sudo cannot undo it, needs
its own trial.

Parts 2 and 3 get a record that amends this one when their trials are done.

On the owner's own computer nothing changes, apart from keys being taken out of the test run's
environment. Code run there is not isolated, and the product pages say so.

## Docker style

- Only an adapter calls the `docker` command. No Python library for Docker is added.
- Every option is given as a list item, never through a shell.
- Images are pinned by digest. A change of digest is a reviewed change.
- Containers are removed after use. Never `--privileged`, never the Docker socket, never the
  runner's home or work folder.

## Consequences

- A test that turns harmful finds no key, no home folder and no network.
- Every project that runs on GitHub needs an image, which setup and the health check must ask for.
  The new required setting is a breaking change under ADR 0001 section 7, so the changelog gives the
  upgrade steps.
- A step that runs tests takes longer. How much is not measured.
- Code still reaches GitHub and Anthropic after part 3, so keeping the keys out matters more than
  the website list.
- Until part 2 is built, code a team member runs itself can read both keys. 0.3.0 waits for all
  three parts, or the owner records that it ships without one.
- A container shares the runner's kernel. A kernel flaw is outside what this protects against.
