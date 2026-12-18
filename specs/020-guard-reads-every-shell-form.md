# 020: The tool guard reads every way a shell or interpreter is started

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub, re-scoped by the owner on 2026-12-18 to what the
  first Vaikhari feature needs)
- **Technical plan:** `docs/plans/020-guard-reads-every-shell-form.md` (drafted with this spec at
  the owner's request of 2026-12-18; checked again after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #89; the independent audit, Pass 1 C3 (Critical); the 18 Dec progress review,
  which confirmed it by test and kept it at Critical.

## Goal

A team member cannot get past the tool guard by starting a shell or an interpreter in a form the
guard does not recognise. Today a shell started with combined flags, or an interpreter named with
its version number, runs inline code that the guard never checks, so on the owner's computer a team
member can print the owner's GitHub sign-in or merge a PR. After this, every such form is checked
the same way, and a form the guard cannot read is blocked.

## Who it is for

- **The owner**, who runs the team on their own computer, where the owner's GitHub sign-in is
  stored, and relies on the guard to keep the team inside its role.

## Out of scope

- A script file the team member wrote and then runs by name. The guard already treats this as a
  known limit, with the project's checks and branch rules behind it; a later spec can close it.
- Changing what a role may do. The rules stay as spec 001 AC25 to AC30 and spec 002 AC24 and AC29
  state them; only the ways of reaching a shell or interpreter change.
- Commands typed by the owner in their own session with no team step, which the guard does not
  limit (spec 001 AC29).

## Journeys

1. **Combined flags.** During a step, a team member runs a shell with its inline-code flag joined
   to other flags, for example a login shell asked to print the GitHub token. The guard checks the
   inline code as it does for the plain form, blocks it and says why.
2. **A versioned interpreter.** A team member runs an interpreter named with its version, or by its
   full path, with inline code that writes a protected area. The guard treats it as that
   interpreter and blocks the write.
3. **Windows shells.** On Windows, a team member runs PowerShell or the Windows command prompt with
   a command to run. The guard checks that command the same way.
4. **A form the guard cannot read.** A team member starts a shell or interpreter in a form the guard
   cannot take apart, such as encoded inline code. The guard blocks it and says to write the command
   plainly.
5. **Ordinary use.** A team member runs the project's tests through a versioned interpreter, or a
   shell script by name. Nothing changes: these run as before.

## Assumptions

- The shells and interpreters in scope are the ones the guard already knows (bash, sh, zsh,
  Python, Node, Perl, Ruby) plus PowerShell and the Windows command prompt. The owner confirmed
  PowerShell and the command prompt on 2026-12-18.

## Acceptance criteria

- **AC1** When a team member runs a shell whose inline-code flag is joined to other flags (for
  example `-lc`, `-ec` or `-xc`), the guard checks the inline code exactly as it checks the plain
  `-c` form, and blocks it when the plain form would be blocked. (issue #89, audit Pass 1 C3)
- **AC2** When a team member runs a shell with a long option before its inline-code flag (for
  example `--login -c`), the guard checks the inline code the same way. (edge case of AC1)
- **AC3** When a team member runs an interpreter named with a version number (for example
  `python3.12` or `python3.13`), the guard treats it as that interpreter. (issue #89, audit Pass 1
  C3)
- **AC4** When a team member runs a shell or interpreter by its full path, or with the `.exe`
  ending on Windows, the guard treats it as the shell or interpreter it names. (edge case of AC3)
- **AC5** When a team member runs PowerShell or the Windows command prompt with a command to run,
  the guard checks that command as it checks inline code for other shells. (owner, 2026-12-18;
  spec 001 names Windows as the owner's computer)
- **AC6** When a team member passes a shell or interpreter inline code in a form the guard cannot
  read as text (for example PowerShell's encoded command), the guard blocks it. (spec 002 AC29: when
  in doubt the harness blocks)
- **AC7** Each block in AC1 to AC6 gives the same reason the plain form would get, or for AC6 a
  reason that says the form cannot be checked and asks for the command to be written plainly. The
  reason never repeats a secret the command would have printed. (spec 001 AC25, failure message
  rule)
- **AC8** A shell or interpreter in any form from AC1 to AC5 that runs inline code with no
  protected path, no owner-only action and no secret runs as before, for every role.
  (non-regression)
- **AC9** A versioned interpreter or a shell started without inline code, for example to run the
  project's tests or a script by name, runs as before. (non-regression)
- **AC10** The rules for every role apply to every form in AC1 to AC6; no role is exempt.
  (spec 001 AC29, AC30)

## Decisions

- Blocking the unreadable form (AC6) follows "when in doubt the harness blocks" (spec 002 AC29).
- Builds on spec 001 AC25 and AC29 and spec 002 AC24 and AC29; it replaces none of their criteria.
- PowerShell and the command prompt are in scope (AC5): the owner said yes on 2026-12-18, because
  the owner works on Windows.
