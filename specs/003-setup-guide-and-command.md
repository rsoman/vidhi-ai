# 003: Setup guide and setup command

- **Status:** approved (the owner merged PR #29, 2026-12-15); built in the PR that adds plan 003
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari moves onto the harness)
- **Technical plan:** `docs/plans/003-setup-guide-and-command.md`
- **Source:** issue #2, the owner's answers in its thread (2026-12-15), issue #28.

## Goal

A developer who wants the AI delivery team on their project can set the harness up and reach a
first team run, whether the project is new (an empty repository, built from scratch with the team)
or already exists and moves onto the harness (as Vaikhari does). They get from no harness files to
that first run on a small issue by following one guide, with a command that
does the routine parts. They never need to read the harness's source, and no step puts a private
key or token into a log, a commit or a chat.

## Words used

"Project" always means the owner's application repository (for example Vaikhari), never the
harness or the harness repository. "Owner", "agent App" and the other words used here are defined
once in [docs/product: Words used](../docs/product/README.md#words-used).

## Who it is for

- **An owner setting the harness up for the first time**: the person who owns a project on GitHub
  and will approve and merge its PRs, with Claude Code and a Claude subscription, on Windows, macOS
  or Linux. Applying the GitHub settings needs admin rights on the repository. The first one is
  Ravi, setting the harness up in Vaikhari.
- **The harness maintainer**, who keeps the guide true for each release.

## Out of scope

- Creating the owner's agent GitHub App. The guide explains it step by step; GitHub's own pages
  do it. Scripting it can come later.
- Workflows that run the team from GitHub (issues #19, #20, #21). When one ships, its release adds
  its own setup step to the guide.
- Upgrading a project that already uses the harness (spec 001 AC19).
- Running agents on an API key or another provider (issue #8).
- Anything for a second project before one exists (spec 001, out of scope).

## Journeys

1. **Prepare.** The owner reads the guide, installs what it lists, creates their own agent App,
   installs it on the project and keeps its private key on their computer.
2. **Set up the files.** In the project folder, the owner runs the setup command of the harness
   version they want. It looks at the repository, suggests the stack and the folders, asks what it
   cannot guess, and shows every file it will add. Nothing is written until the owner says yes.
3. **Set up GitHub.** The command asks whether to apply the GitHub settings now or by hand from
   the guide. If now, it shows each change and asks before making it.
4. **Check.** The health check confirms that the files agree with each other and, when asked, that
   GitHub has every setting the version needs. It names whatever is missing.
5. **Review and run.** The owner opens a PR with the new files, merges it, then runs the team on
   a small issue.

## Assumptions

- Moving Vaikhari onto the harness is the first real run of the guide. What trips there is fixed in the guide
  before v0.2.0 is released, and the time it took is recorded there (owner, answer 6, 2026-12-15).
  "Under an hour" is measured that way, not by a test.
- One harness version per computer, as spec 001 assumes. If issue #28 later shows that projects
  can run different versions side by side, the guide changes then (owner, 2026-12-15).

## Acceptance criteria

Sources: issue #2 (draft steps and draft criteria), the owner's answers of 2026-12-15 in the
issue 2 thread (numbered 1 to 6 below), issue #28.

### The guide

- **AC1** The guide takes an owner new to the harness, in order, from a repository with no harness files to a
  first team run on a small issue. Each step says what it is for and how to tell that it worked.
  (issue #2)
- **AC2** The guide says that each owner creates their own agent App, which permissions it needs
  (repository contents, issues and pull requests, read and write; no workflows; no webhook), and
  that it is installed only on the owner's own projects. (issue #2, gap found in drafting)
- **AC3** The guide keeps the agent App's private key on the owner's computer only. It says to
  add a secret to GitHub only when a harness workflow of the version in use needs it, and names
  that workflow. (answer 1)
- **AC4** The guide lists every GitHub setting the harness version needs, with its name and what
  goes in it. A setting that a harness workflow of that version reads and the guide does not list
  fails the harness's own checks. (issue #2 step 3)
- **AC5** The guide and the setup command both tell the owner that every project on one computer
  must use the same harness version, and that moving one project to another version means moving
  them all. Issue #28 may relax this later; this spec does not wait for it. (owner, 2026-12-15;
  spec 001 assumption)
- **AC6** The release notes' setup steps point to the guide instead of repeating them, so the
  two cannot disagree. (found in drafting: the v0.1.0 notes ask for a secret no workflow uses)

### The setup command

- **AC7** The owner runs the setup command of the version they want from the project folder,
  without installing the harness first. Every place in the written files that names the harness
  version names that same version. (issue #2, answer 2)
- **AC8** The command suggests the project's stack from what the repository holds, and asks for
  the test folders, the protected areas and the approvers, offering what it found as the default.
  In a new, empty repository it has nothing to suggest and asks without a default. It takes the
  repository's name from its GitHub remote, and asks when there is none. (issue #2, answer 3;
  new projects, owner, 2026-12-15)
- **AC9** Before writing, the command lists every file it will add. It writes nothing unless the
  owner confirms. Declining leaves the folder exactly as it was, and setup goes on to the GitHub settings
  ([spec 058](058-setup-goes-on-without-the-files.md)). (issue #2 draft criteria,
  answer 3)
- **AC10** When a file the command needs already exists, it adds the harness's entries to it and
  keeps every entry the project already had, unchanged. It shows the merged file before writing,
  as part of AC9, so the owner never has to merge by hand. A file the harness owns whole that
  already exists is left as it is and named. Run again after a partial setup, it adds only what is
  missing. (answer 3; owner, 2026-12-15: the command does the edits, not the owner)
- **AC11** After writing, the command runs the health check and shows its result. The files it
  writes pass the health check as written. (issue #2 draft criteria)
- **AC12** Outside a git repository, the command stops, says why and writes nothing. (edge case)
- **AC13** Every question can be answered up front, so the command can run with no questions.
  An answer that is missing then stops it, naming the answer, before anything is written. (edge
  case, needed for repeatable setups)

### GitHub settings

- **AC14** After the files, the command asks whether to apply the GitHub settings now or by hand
  from the guide. Choosing by hand changes nothing on GitHub and names the guide section to follow.
  (answer 4)
- **AC15** When applying, the command shows each change (the setting, its value today and its new
  value) and asks before each one. It makes only the changes the owner confirms, and ends by
  saying which were made and which were skipped. (issue #2, answer 4)
- **AC16** The settings the command can apply are the approvers, the agent App's name, and the
  default branch's protection: changes only through a PR, one approval, the harness checks must
  pass, and only the owner may bypass. (issue #2 steps 3 and 8)
- **AC17** The command never sets, reads, prints or stores a private key or token. None reaches a
  file, a log, a commit or the screen. (issue #2 draft criteria)
- **AC18** When GitHub refuses a change, for example because the owner is not signed in or lacks
  the right, the command names the change and the reason, keeps the changes already made, and can
  be run again to finish. (edge case)

### Health check of GitHub

- **AC19** When asked, the health check also reports each setting from AC4 that is missing or
  wrong on GitHub for the project's repository: the variables, the default branch's protection,
  the required checks, and whether the agent App is installed. It reports secrets by name only,
  never by value. (answer 5)
- **AC20** When it cannot reach GitHub or lacks the right to read a setting, the health check names
  the check it could not run and does not pass it. (edge case, answer 5)

## Decisions

- Issue #2 and the owner's answers of 2026-12-15 in its thread:
  1. The private key stays on the owner's computer; GitHub gets a secret only when a workflow
     needs it.
  2. The setup command is a command of the harness's own tools, run from the released version
     before the plugin is installed, not a Claude Code command.
  3. It writes files only after the owner confirms, never overwrites, then runs the health
     check.
  4. It can apply the GitHub settings, after asking whether the owner would rather do them by
     hand from the guide.
  5. The health check can also check GitHub.
  6. This spec goes first in its own PR; moving Vaikhari onto the harness is the guide's first real run.
- Owner, 2026-12-15: one version per computer for now, stated in the guide and by the command;
  issue #28 does not block this spec.
- An ADR for how the command reads and changes GitHub settings, if the plan needs anything beyond
  what ADR 0001 and ADR 0003 already allow.
