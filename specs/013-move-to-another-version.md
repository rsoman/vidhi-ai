# 013: One command moves a project to another harness version

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari moves onto the harness)
- **Technical plan:** `docs/plans/013-move-to-another-version.md` (written after the ACs are
  approved)
- **Source:** issue #40, the owner's decisions of 2026-12-15 in the issue 2 thread, spec 001 AC2, AC3,
  AC18 and AC19, spec 003 AC5 and AC7.

## Goal

The owner moves a project to another harness version with one command, which changes every place in
the project that names the version, together, and nothing else. Version pins are never edited by
hand, so they cannot drift apart, and the upgrade is one reviewed PR in the project (spec 001 AC19).

## Who it is for

- **The owner** of a project on the harness, who upgrades when a new version brings something they
  want, or a fix.

## Out of scope

- The changes a breaking release asks a project to make, such as a renamed setting. The command
  lists them from the release notes; the owner makes them in the same PR.
- Opening the PR. The command changes files in the project folder; the owner reviews and opens the
  PR as for any other change.
- Running more than one harness version on one computer. Every project on one computer uses the same
  version (spec 003 AC5); the command reminds the owner of that.
- Upgrading the harness automatically when a version is released.

## Journeys

1. **Move.** In the project folder, the owner runs the command of the version they want to move to.
   It shows the version the project uses today, every place it will change, and what the release
   notes say a project must do between the two versions. It writes only when the owner says yes, then
   runs the health check.
2. **Review.** The owner makes any changes the release notes ask for, opens one PR, and merges it.
   The project then runs on the new version.
3. **Pins already disagree.** Someone edited a pin by hand. The command names each place and the
   version found there, and brings them all to the version asked for.
4. **Wrong version.** The owner asks for a version that does not exist. The command stops before
   writing anything.

## Assumptions

- The project keeps naming its version in each place the harness needs it, including its harness
  settings (owner, 2026-12-15). GitHub does not allow a variable in the line that names a reusable
  workflow's version, so the places cannot be merged into one (issue #40, with GitHub's
  documentation linked there).

## Acceptance criteria

Sources: issue #40 (draft criteria and the owner's decisions of 2026-12-15), spec 001 AC2, AC3, AC18
and AC19, spec 003 AC5 and AC7. Questions for the owner are marked **Owner decision** with the
recommended answer written into the AC.

### Moving

- **AC1** The owner runs the command of the version they want from the project folder, without
  installing that version first. (issue #40, same as spec 003 AC7 for the setup command)
- **AC2** The command changes every place in the project that names the harness version to the
  version asked for, in one go. It changes nothing else in those files, not even spacing or comments.
  (issue #40 draft criteria)
- **AC3** Before writing, it shows the version used today, each place it will change, and each
  change. It writes only on the owner's yes; declining leaves the project exactly as it was. (issue
  #40 draft criteria)
- **AC4** Before asking, it shows what the release notes of every version between the two say a
  project must do, and names each change marked as breaking. It makes none of those changes itself.
  (spec 001 AC18, out of scope above)
- **AC5** After writing, it runs the health check and shows the result, and it says that every other
  project on this computer must move to the same version (spec 003 AC5) and what the owner must do
  on the computer for the new version to load. (issue #40, spec 003 AC5)

### Places that disagree

- **AC6** When the places already name different versions, the command names each place and the
  version found there, then brings them all to the version asked for, with the owner's yes as in AC3.
  (issue #40 draft criteria, spec 001 AC3)

### Refusals and edge cases

- **AC7** A version that does not exist, or is not released, stops the command before anything is
  written, and the message names the version asked for and the latest released one. (issue #40
  draft criteria)
- **AC8** **Owner decision.** Moving to an older version is allowed. The command says it is older,
  and lists the release notes between the two versions as in AC4, so the owner sees what they lose.
  (edge case, recommended: going back is the quickest fix for a bad release)
- **AC9** When the project already uses the version asked for in every place, the command says so and
  changes nothing. (edge case)
- **AC10** When a place cannot be read or changed, for example a file that does not parse, the
  command stops, names the file and the reason, and writes nothing at all, so the project is never
  left half moved. (edge case)
- **AC11** Outside a project on the harness (no harness settings in the folder), the command stops,
  says so, and points to the setup command. (edge case, spec 003)

### Guidance

- **AC12** The setup guide, the release notes' upgrade steps and the health check's message about
  pins that disagree all tell the owner to use this command, not to edit version pins by hand.
  (owner decision, 2026-12-15)

## Decisions

- Owner, 2026-12-15 (issue 2 thread): one command updates every place at once; owners are told not to
  edit pins by hand; the health check stays as the guard against hand edits; the version stays named
  in the project's harness settings.
- **Owner decision needed on AC8.** Recommended yes: allow moving to an older version, with the
  release notes shown. The alternative is refusing it, which leaves hand edits as the only way back
  from a bad release.
- The plan will likely share code with the setup command of spec 003.
