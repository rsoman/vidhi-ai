# 021: Text in any language works on Windows

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub, re-scoped by the owner on 2026-12-18 to what the
  first Vaikhari feature needs)
- **Technical plan:** `docs/plans/021-text-in-any-language-on-windows.md` (drafted with this spec
  at the owner's request of 2026-12-18; checked again after the ACs are approved)
- **Plan review:** not needed
- **Source:** issue #90; the independent audit, Pass 2 C1; the 18 Dec progress review, which found
  git's output fixed in issue #75 and the rest still open.

## Goal

On Windows, every step reads what Claude Code, GitHub's command-line tool, uv and the project's
own commands print, and sends text to GitHub, without garbling or crashing on characters outside
the computer's default code page. The owner works on Windows (spec 001), and a single accented
name, a non-Latin script or an emoji in a finding should never stop a step.

## Who it is for

- **The owner**, who runs the team on a Windows computer and reads what the team posts on GitHub.

## Out of scope

- Git's own output, already read as UTF-8 since issue #75.
- Files the project stores in another encoding: the harness reads project files as it does today.
- The language the team writes in. This spec only makes sure text survives; it does not translate.

## Journeys

1. **A finding with an accent.** During a review on Windows, the lead engineer writes a finding
   that quotes a file called `résumé.md`. The finding appears on the PR exactly as written, and the
   step finishes.
2. **A non-Latin script.** A project's product copy is in Hindi. The engineer's summary quotes a
   line of it. The comment on the PR shows the Hindi text unchanged.
3. **Odd bytes.** A program prints a few bytes that are not valid text. The step goes on, with
   those bytes shown as a replacement mark, and finishes as it would have.
4. **The project's tests.** The project's test command prints test names in any language. The step
   that runs the tests reads the result and goes on.

## Assumptions

- UTF-8 is the encoding Claude Code, GitHub's command-line tool and uv use for what they print, on
  every platform.

## Acceptance criteria

- **AC1** On a computer whose default code page is not UTF-8, the text a step reads from Claude
  Code reaches the PR's comments, findings and run record exactly as Claude Code wrote it, for any
  language, emoji included. (issue #90, audit Pass 2 C1)
- **AC2** On such a computer, a comment or finding the harness posts through GitHub's
  command-line tool appears on GitHub exactly as written, for any language. (issue #90, edge case:
  text sent, not only read)
- **AC3** On such a computer, the messages the harness shows from uv and from GitHub's
  command-line tool show their characters unchanged. (issue #90)
- **AC4** When a program prints bytes that are not valid UTF-8, the step does not stop: those
  bytes show as a replacement mark and the step finishes as it would have otherwise. (failure case)
- **AC5** Running the project's own commands, such as its test command, never fails a step because
  of the characters those commands print. (audit Pass 2 C1, edge case)
- **AC6** AC1 to AC5 hold on Windows, macOS and Linux alike. (spec 001: the owner works on
  Windows; non-regression elsewhere)

## Decisions

- Follows the fix of issue #75 for git's output (commit 6bde185): read program output as UTF-8,
  replacing what is not valid.
- Builds on spec 001 and spec 002; it replaces none of their criteria.
