# 065: A project's tests can use a database and other services

- **Status:** approved (owner); built (issue #266)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #266)
- **Technical plan:** `docs/plans/065-tests-can-use-a-database.md` (written by the engineer after the
  ACs are approved)
- **Plan review:** needed
- **Source:** issue #266 and the owner's answers of 2026-12-25. Builds on specs 063 and 064, and
  changes spec 063 AC2 and AC11 for services.

## Goal

Tests that need a database run when the harness checks them on GitHub, and still cannot reach the
internet or the machine they run on.

## Out of scope

- Services outside the machine, such as a hosted database.
- The commands the team types itself. They have no services until issue #221.
- Starting services on the owner's own computer.
- Keeping data from one test file to the next.
- The setup command writing services. The owner adds them by hand, from the guide.

## Journeys

1. **Add a database.** The owner adds a service to a kind of test: its image, the values it starts
   with and a command that succeeds once it is ready. The same kind of test names the values that
   tell its tests how to connect.
2. **A step on GitHub.** The harness starts the database, waits until it is ready, runs the tests,
   and removes it.
3. **On the owner's computer.** The owner runs their own database, as today.

## Assumptions

- A service is a program that tests talk to while they run, such as a database or a message queue.
- A service gets 2 minutes to become ready, 4 GB of memory and 512 processes.
- Two services that use the same port cannot run together. The harness cannot know this before
  starting them, so it shows as a service that stopped.
- The password in the settings guards nothing: the database holds only test data and is removed.

## Acceptance criteria

- **AC1** A kind of test can name services. Each has a name, an image with its version tag and
  digest, fixed values it starts with and a command that succeeds once it is ready. Any image can be
  named. (issue #266; owner, 2026-12-25)
- **AC2** On GitHub, the services come from the default branch and are started before the tests, and
  no test runs until each is ready. Installing what the tests need runs without them. (issue #266;
  spec 063 AC4, AC5)
- **AC3** On GitHub, a test reaches its services at `localhost` on their usual ports, and nothing
  else: not the internet and not the machine it runs on. (issue #266; changes spec 063 AC2)
- **AC4** Each run of a test file gets freshly started services, so what one run writes is not seen
  by the next, also between the two runs of one file that a check makes. (failure case: a new test
  must not pass or fail because of an earlier one)
- **AC5** Services and their data are removed after each run, also when it fails or is stopped.
  (issue #266)
- **AC6** A service may run as its image's own user, also as administrator inside its container,
  with the container service's usual rights. It is never privileged, gets no added rights, cannot
  reach the machine's files and is given no key, token or sign-in. Changes spec 063 AC2 for services
  only. (issue #266; spec 063 AC1)
- **AC7** On GitHub, when a service's image cannot be fetched, or the service stops, is not ready
  within 2 minutes or passes 4 GB of memory, the step stops, names the service, says which of these
  happened and what to do, and gives no verdict on the tests. (failure case; spec 063 AC8)
- **AC8** On GitHub, a service image named without a digest is refused before any work. The setup
  command never adds a service. It adds or updates a service image's digest on the owner's yes
  (the same exception to spec 003 AC10 as for a test image). The health check fails a service image
  without a digest and warns about an old one. (spec 063 AC6, AC10, AC13)
- **AC9** On GitHub and on a computer, a kind of test's tests are given its fixed values, so they can
  be told how to connect. On a computer the harness starts no service. (owner, 2026-12-25; spec 064
  AC4)
- **AC10** The setup guide shows a database example whose ready command checks over the network
  address, and says that on a computer the owner runs the database. (issue #266)
- **AC11** The release notes say that services work only in the harness's own checks on GitHub, and
  that the team's own test runs do not have them until #221. This replaces the sentence of spec 063
  AC11 that tests needing a database do not work. (owner, 2026-12-25)

## Decisions

- Owner, 2026-12-25: a project can name any image as a service; on a computer the owner runs the
  database; the team's own runs get no database until #221.
- A trial in a cloud container on 2026-12-25 showed a PostgreSQL service and a test sharing a
  network of their own, with no other network. It was not run on a GitHub runner.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Name a PostgreSQL service for the Python tests | A test writes a row and reads it back |
| AC2 | Make the service slow to start, and let the install command try to connect to it | The test still finds it. The install command does not |
| AC3 | Let one test connect to the service, to a website and to the machine | Only the service answers |
| AC4 | Let one test file create a table and the next look for it | The table is not there |
| AC5 | Stop a run part way, then list containers and stored data | None is left |
| AC6 | From a test, ask the service to list its settings and the machine's files | No key and no file of the machine |
| AC7 | Name a digest that does not exist; a ready command that always fails; a service that exits | `The image of the service "db" could not be fetched, so no test was run. Check its name and digest.` `The service "db" was not ready after 2 minutes, so no test was run. Check its ready command and its values.` `The service "db" stopped, so no test was run. Check the values it starts with, and that no other service uses its port.` `The service "db" used more than 4 GB of memory, so no test was run.` |
| AC8 | Name `postgres:16` with no digest | `The service image "postgres:16" has no digest. Run the setup command (harness-init) to add it.` |
| AC9 | Name a connection value, then run the check on a computer with no database | The test gets the value and fails to connect. Nothing is started |
| AC10 | Read the setup guide | The example and the sentence are there |
| AC11 | Read the release notes | Both statements are there |
