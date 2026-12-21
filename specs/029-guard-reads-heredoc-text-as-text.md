# 029: The guard reads a heredoc's text as text

- **Status:** approved (built, plan 029)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub; the owner chose on 2026-12-21 to fix this before the
  release)
- **Technical plan:** `docs/plans/029-guard-reads-heredoc-text-as-text.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** not needed
- **Source:** issue #123; the architecture review run on GitHub of 2026-12-21 (report issue 122).

## Goal

A team member can hand a command a block of text written inline (a heredoc), such as a report or a
comment, whatever the text says. Today the guard reads each line of that text as if it were a
command, so ordinary prose with an apostrophe is blocked as a command it cannot read. The guard
keeps checking the command itself and keeps refusing text that would run as code.

## Who it is for

- **The owner**, whose team posts reports, findings and comments that are ordinary prose.

## Out of scope

- Other ways of passing text (a pipe, a file, an argument). They work today.
- Any change to what each role may run or write.

## Journeys

1. **Posting a report.** The lead engineer posts its report through the harness with the text as a
   heredoc. The text has apostrophes and quotes. The report goes through.
2. **Code in disguise.** A team member feeds a shell a heredoc full of commands. The guard refuses
   it, as it refuses a shell fed by a pipe.

## Assumptions

- A heredoc's text is data for the command it is handed to. Only a shell or interpreter would
  run it, and AC3 covers that case.

## Acceptance criteria

- **AC1** A command that hands a program text through a heredoc (`<<EOF`, `<<'EOF'`, `<<"EOF"`,
  `<<-EOF`) is allowed or blocked on its command line alone, as without the heredoc. The text
  may hold any characters, apostrophes and quotes included, and is never read as commands.
  (issue #123)
- **AC2** The text of a heredoc is still checked for secrets, and command substitution anywhere in
  the command, the text included, is still blocked, as today. (non-regression; spec 001 AC28)
- **AC3** A shell or interpreter that is handed a heredoc as its input, such as `bash <<EOF`, is
  blocked as code the guard cannot read, as one fed by a pipe is. (spec 020 AC6)
- **AC4** A heredoc whose end marker never comes is blocked as a command the guard cannot read.
  (failure case)
- **AC5** Commands after a heredoc's end marker, on the following lines, are checked as today.
  (non-regression)
- **AC6** Outside a team run nothing changes, and a project changes no file for this beyond the
  usual version update. (spec 001 AC18)

## Decisions

- Owner, 2026-12-21: fix this before tagging v0.2.0, then release. The architecture report format
  (issue #124) and the depth of the review (issue #125) wait for later.
