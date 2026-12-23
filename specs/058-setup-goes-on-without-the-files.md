# 058: Setup goes on without the files

- **Status:** approved (owner, PR #202)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #201)
- **Technical plan:** `docs/plans/058-setup-goes-on-without-the-files.md` (written by the engineer
  after the ACs are approved)
- **Plan review:** not needed
- **Source:** issue #201; the owner's setup of vidhi-ai on 2026-12-23 (PR 198). Amends spec 003 for a "no" to the
  files.

## Goal

An owner who wants only the GitHub settings, such as missing labels, gets them without taking new
files into the project.

## Out of scope

- Choosing single files: the files stay one question.

## Journeys

1. The owner runs setup in a project that works already. It proposes files and the owner says no. It
   goes on to the GitHub settings, and the owner says yes to the labels.

## Assumptions

None.

## Acceptance criteria

- **AC1** When the owner says no to the proposed files, no file is written and setup goes on to the
  GitHub settings. (PR 198)
- **AC2** When the project has no harness settings file and the owner says no to the files, setup ends and
  says that the GitHub settings need that file first. (failure case)
- **AC3** At the end, setup says which part was left out and that running it again offers it again.
  (edge case)

## Decisions

None.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Setup in a project with settings; no to the files, yes to the labels | No file changed, and the labels exist |
| AC2 | Setup in an empty project; no to the files | "Stopped: the GitHub settings need .harness/project.toml. Run setup again and say yes to the files." |
| AC3 | The first case | "Files: left out. Run setup again to get them." |
