# 035: The project names the checks that must pass before merge

- **Status:** approved (owner); not built yet (issue #105)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #105)
- **Technical plan:** `docs/plans/035-the-project-names-its-required-checks.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** needed
- **Source:** issue #105; the owner's answers of 2026-12-22 in the project thread.

## Goal

A project cannot silently end up with nothing that runs its own test suite before merge. The owner
names the project's own checks, and the health check fails until GitHub requires each of them.

## Who it is for

- **The owner**, who relies on merge being blocked when the project's tests fail.

## Out of scope

- Writing the project's test or release workflows. Its stack and releases are its own.
- Running the project's full test suite inside the harness.
- Proving that a named check really runs the suite. The harness sees only the check's name.

## Journeys

1. **Setup.** The setup command asks for the names of the project's own checks, offering the ones
   it finds, writes them into the settings and, on the owner's yes, requires them on the default
   branch.
2. **Health check.** The owner asks the health check to look at GitHub. It names each listed check
   that is not required and says how to require it.
3. **Nothing listed.** A project that lists no check fails the health check, which says why.

## Assumptions

- A check is "required" under the same branch rules that already count for the harness's own
  checks: rules on the default branch that only the owner may bypass.
- A new project with no tests yet fails the health check on GitHub until it has a check to name.
  The owner accepted this on 2026-12-22.

## Acceptance criteria

- **AC1** The owner lists the project's own required checks by name in the project's settings.
  (issue #105)
- **AC2** When the list is missing or empty, the health check that looks at GitHub fails and says
  that the harness does not run the project's full test suite and how to name a check. (owner's
  answer 2026-12-22)
- **AC3** A list that holds only the harness's own checks counts as empty. (edge case: the
  harness's checks do not run the suite)
- **AC4** When a listed check is not required on the default branch, the health check fails and
  says how to require it. (issue #105)
- **AC5** When several listed checks are not required, the health check names all of them in one
  run. (the failure message rule, spec 018 AC6)
- **AC6** When the health check cannot read the branch rules, it names the check it could not run
  and does not pass it. (spec 003 AC20)
- **AC7** The setup command asks for the check names, offering as the default those it finds on
  the default branch. (issue #105; spec 003 AC8)
- **AC8** The check names can be answered up front, so the setup command runs with no questions.
  (spec 003 AC13)
- **AC9** When the owner names no check during setup, the command finishes and says that the
  health check will fail until one is named. (edge case: a new project)
- **AC10** When the owner accepts the branch protection change, the setup command requires the
  listed checks together with the harness's own and keeps every check already required. (issue
  #105; spec 003 AC15)
- **AC11** The setup guide says that the harness does not run the project's full test suite and
  that the project needs its own required check that does. (issue #105)
- **AC12** The release notes mark this change as breaking and say what an existing project adds.
  (spec 001 AC18)

## Decisions

- Owner, 2026-12-22: an empty list fails the health check; it does not warn.
- Adds to spec 003 AC19. The health check without the GitHub option is unchanged.
