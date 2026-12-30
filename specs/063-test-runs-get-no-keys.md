# 063: The tests the harness runs get no keys

- **Status:** approved (owner); built (issue #218)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #218)
- **Technical plan:** `docs/plans/063-test-runs-get-no-keys.md` (written by the engineer after the
  ACs are approved)
- **Plan review:** needed
- **Source:** issue #218, ADR 0011 (part 1), and the owner's answers of 2026-12-24 and 2026-12-25.
  Changes SAFE-13 and SAFE-45 only by going further.

## Goal

A test written by the team, harmful by mistake or on purpose, is handed no key when the harness runs
it. On GitHub it also cannot read one, or reach the network or anything else on the machine.

## Out of scope

- The other commands the team types itself, also when they run tests. Until issue #221, those can
  still read the keys.
- The list of websites the team may reach, and the network while packages are installed (#221).
- Isolating anything on the owner's own computer. A test run there can still reach the network, the
  owner's files, saved sign-ins and other programs that are running.
- Tests that need the network while they run, or another service such as a database (issue #266).
- Tests that read the project's past commits.
- Images that the harness builds and publishes itself.
- Which test files the harness checks for failing first. It looks at the same file names as today,
  so a change whose only new tests are named `*.spec.ts` still fails the tests step (issue #265).

## Journeys

1. **Setting up.** The owner runs the setup command and accepts or changes the image it suggests.
   The harness looks up the image's digest and writes it. A project with two kinds of test can give
   each its own image.
2. **A step on GitHub.** The team writes tests. The harness installs what the project needs, then
   runs the tests in a throwaway container, and judges them as before.
3. **A step on the owner's computer.** The harness runs the tests as before, but with no key and an
   empty home folder.

## Assumptions

- The harness runs a test for two reasons: to see that a new test fails before the code exists, and
  to prove that a fix works. Both follow this spec, also when a team member starts the proof with
  `harness-ledger check` or by closing a bug.
- One check is everything the harness runs in one go: the new tests of one change, or one fix proof.
- One test file may run for 10 minutes, with 4 GB of memory and 512 processes. Installing may take
  15 minutes. A result report may be 10 MB.
- A project needs no install command when its image already holds everything.
- The plan keeps these limits inside the time GitHub and Claude Code allow for a step and for a
  command.
- The image holds what the harness needs to prepare the copy, including git. The suggested ones do.
- A kind of test is one of the test commands in the project settings, such as the Python tests or
  the browser tests.
- An image's age is counted from the day it was built, as its registry states it.
- With an empty home folder, a tool may download its cache again, and a test that relies on a
  private setting kept there fails.

## Acceptance criteria

- **AC1** Every test run the harness starts, on GitHub and on a computer, gets an empty home folder
  and only the basic settings a program needs to start: no key, token or sign-in of Claude, GitHub
  or anything else. (issue #218; owner, 2026-12-24: the home folder on a computer too)
- **AC2** On GitHub such a run happens in a throwaway container with no network. It does not run as
  administrator, it cannot start more than 512 processes, and it cannot reach the harness's
  processes, the machine's files or the container service. The container is removed afterwards.
  (ADR 0011)
- **AC3** The container gets a copy of the files being tested, made a new repository with one commit
  and nothing of the project's history. For a fix proof these are the commit before the fix with the
  new test added, and the fixed commit. Making the copy runs none of the project's code. The harness
  never runs, or reads as settings, anything the run wrote. It reads only the result report, and
  only when that is an ordinary file of at most 10 MB. (ADR 0011; owner, 2026-12-25)
- **AC4** On GitHub, what the tests need is installed by the project's own install command, in an
  earlier container that also has no key. Each kind of test can name its own install command. It
  runs once per kind of test and copy of the code, and its result is used by that check alone.
  (ADR 0011; owner, 2026-12-25)
- **AC5** On GitHub, the image, the install command and the test commands come from the default
  branch, so a pull request cannot change how its own tests are run. (ADR 0011)
- **AC6** A project names one image for its tests, and any kind of test can name its own instead.
  Every image is named with its version tag and its digest, the exact fingerprint of one build. On
  GitHub, an image named without a digest is refused before any work, with a message that says to
  run the setup command. (ADR 0011; owner, 2026-12-24 and 2026-12-25)
- **AC7** On GitHub, when a kind of test has no image, every team step that can run these tests (tests, bug
  reproduction, test review, triage, fix, code review, QA and bug check) stops before the team does
  any work and says what to set. The harness never runs the tests outside a container instead.
  (ADR 0011; failure case)
- **AC8** On GitHub, when containers are not available, the image cannot be fetched or lacks what the
  harness needs, or the install command fails, the step stops, says which of these happened and what
  to do, and gives no verdict on the tests. (failure case)
- **AC9** A test run that passes the time limit, on GitHub or a computer, or the memory limit on
  GitHub, is stopped and reported as that. It never counts as a test that failed for the right
  reason, or as proof of a fix. (failure case; spec 002 AC10)
- **AC10** The setup command suggests an official Python, Node or browser testing image, looks up its
  digest and writes it, so the owner never types one. It also asks for the install command of each
  kind of test. For an image already named without a digest, or with an older one, it shows the
  change and writes it on the owner's yes (an exception to spec 003 AC10, for the image only). Every
  answer can be given up front. When the digest cannot
  be looked up, it writes none and ends by saying that the health check will fail until the image is
  set, and how to set it (an exception to spec 003 AC11). The setup guide covers the image and the
  install command. The health check fails a project that has the harness's GitHub workflows and a
  kind of test with no image with a digest, naming the setting. (spec 003 AC10, AC11, AC13, AC19;
  owner, 2026-12-25)
- **AC11** The release notes mark this as a breaking change and give the upgrade steps. They say that
  on GitHub, tests that need the network, another service such as a database, or past commits do
  not work; that browser tests work when the image holds the browser and the test starts
  everything it opens itself; and that the team's own commands can still read the keys until #221.
  (ADR 0001 section 7; owner, 2026-12-25)
- **AC12** An automated check shows that a test run started by the harness is not handed a made-up
  key placed in the environment or the home folder, and on GitHub cannot read one placed in the
  environment, the home folder or the running harness. (issue #218)
- **AC13** The health check warns, without failing, when an image was built more than 60 days ago,
  and says to run the setup command, which offers the newest build of the same tag. When there is no
  newer build, the warning says to choose a newer version. On GitHub the warning shows on the pull
  request's checks. When the age cannot be read, it says it was not checked. (owner, 2026-12-25)

## Decisions

- ADR 0011, part 1: the project's code runs in a container without keys.
- Owner, 2026-12-24: test runs get an empty home folder on a computer too. ADR 0011 says only the
  keys change there, so the record that settles #221 also records this.
- Owner, 2026-12-25: the copy becomes a new one-commit repository in the container. ADR 0011 says
  the container gets no Git folder at all, so that record covers this too.
- Owner, 2026-12-24: each project names its own image; images published by the harness may come
  later.
- Owner, 2026-12-24: this spec covers #218 alone; #221 is specified after its trials.
- Owner, 2026-12-25: one image per kind of test with one default, the setup command looks up
  digests, and the health check warns about images older than 60 days.
- The spec has 13 criteria and stays whole, because the last three changes only work with the
  image rules above them.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Set made-up keys, put a marker file in the home folder, run a test that prints both | Neither is there |
| AC2 | On GitHub, run a test that opens a web page, lists the processes, prints its user, lists `/home`, asks the container service for a list and starts 600 processes | The page and the service fail, only the run's own processes and files show, the user is not the administrator, not all 600 processes start, and no container is left |
| AC3 | Let a test list its history, write a link where the report goes and write a settings file; then write a report over 10 MB | One commit. `The test report was not read: it is not an ordinary file.` The settings file changes nothing. `The test report was not read: it is larger than 10 MB.` |
| AC4 | On GitHub, two Python test files and one browser test file in one check, each kind with an install command that prints the settings it can see and counts its runs; then run the check again | Each kind installs once per copy of the code, sees no key, and installs again the second time |
| AC5 | Change the image in a pull request | The run uses the default branch's image |
| AC6 | Give the browser tests their own image; then name `python:3.12` | The browser tests use it. `The test image "python:3.12" has no digest. Run the setup command (harness-init) to add it.` |
| AC7 | Remove the image and start the tests step on GitHub | `No test image is set. Name one in the project settings; the setup guide says how.` No team run starts |
| AC8 | Stop the container service; name a digest that does not exist; use an image without git; let the install command exit with an error | `Containers are not available on this machine, so no test was run. Run the step where Docker works.` `The test image python:3.12 could not be fetched, so no test was run. Check its name and digest.` `The test image python:3.12 has no git, so no test was run. Name an image that has it.` `The install command failed, so no test was run. Fix the command in the project settings.` |
| AC9 | Let a test sleep for longer than the limit; on GitHub, let one take more than 4 GB of memory | `The test run was stopped after 10 minutes.` `The test run was stopped: it used more than 4 GB of memory.` The check does not pass |
| AC10 | Run the setup command in a project with no image; in one with an older digest; again with no connection; then the health check | The suggested image is written with its digest. `python:3.12 has a newer build. Write its digest? [y/N]` `The digest of python:3.12 could not be looked up, so no image was written. The health check will fail until you run this command again with a connection.` The health check says `No test image with a digest is set for tests/. Run the setup command (harness-init).` |
| AC11 | Read the release notes | The breaking change, the upgrade steps and the limits are there |
| AC12 | Read the automated checks of the harness | The made-up key check is there and passes |
| AC13 | Name a build 75 days old with a newer one; one with no newer build; then one whose age cannot be read | `Warning: the test image python:3.12 was built 75 days ago. Run the setup command (harness-init) to update it.` `Warning: the test image python:3.12 was built 75 days ago and has no newer build. Choose a newer version.` `The age of the test image python:3.12 was not checked.` Each time the check passes, and on GitHub the warning shows on the pull request's checks |
