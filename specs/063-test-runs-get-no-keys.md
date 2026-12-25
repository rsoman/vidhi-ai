# 063: The tests the harness runs get no keys

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #218)
- **Technical plan:** `docs/plans/063-test-runs-get-no-keys.md` (written by the engineer after the
  ACs are approved)
- **Plan review:** needed
- **Source:** issue #218, ADR 0011 (part 1), and the owner's answers of 2026-12-24. Changes SAFE-13
  and SAFE-45 only by going further.

## Goal

A test written by the team, harmful by mistake or on purpose, finds no key when the harness runs it.
On GitHub it also cannot reach the network or anything else on the machine.

## Out of scope

- The commands the team types itself, also when they run tests. Until issue #221, those can still
  read the keys.
- The list of websites the team may reach, and the network while packages are installed (#221).
- Isolating anything on the owner's own computer. A test run there can still reach the network, the
  owner's files and other programs that are running.
- Tests that need the network or another service, such as a database, while they run.
- Images that the harness builds and publishes itself.

## Journeys

1. **Setting up.** The owner runs the setup command or follows the guide, and names the image the
   project's tests run in. The harness suggests an official Python or Node image.
2. **A step on GitHub.** The team writes tests. The harness installs what the project needs, then
   runs the tests in a throwaway container, and judges them as before.
3. **A step on the owner's computer.** The harness runs the tests as before, but with no key and an
   empty home folder.

## Assumptions

- The harness runs a test for two reasons: to see that a new test fails before the code exists, and
  to prove that a fix works. Both follow this spec.
- One test file may run for 10 minutes, with 4 GB of memory and 512 processes. Installing may take
  15 minutes. A result report may be 10 MB.
- A project needs no install command when its image already holds everything.
- With an empty home folder, a tool may download its cache again, and a test that relies on a
  private setting kept there fails.

## Acceptance criteria

- **AC1** Every test run the harness starts, on GitHub and on a computer, gets an empty home folder
  and only the basic settings a program needs to start: no key, token or sign-in of Claude, GitHub
  or anything else. (issue #218; owner, 2026-12-24: the home folder on a computer too)
- **AC2** On GitHub such a run happens in a throwaway container with no network. It does not run as
  administrator, and it cannot reach the harness's processes, the machine's files or the container
  service. The container is removed afterwards. (ADR 0011)
- **AC3** The container gets a copy of the project's files at the commit being tested, without the
  Git history. The harness never runs, or reads as settings, anything the run wrote. It reads only
  the result report, and only when that is an ordinary file of at most 10 MB. (ADR 0011)
- **AC4** What the project needs is installed by the project's own install command, in an earlier
  container that also has no key. The result is used by that run alone. (ADR 0011)
- **AC5** The image, the install command and the test commands come from the default branch, so a
  pull request cannot change how its own tests are run. (ADR 0011)
- **AC6** A project names its image by digest, the exact fingerprint of one version. An image named
  without a digest is refused before any work, with a message that says how to add it. (ADR 0011;
  owner, 2026-12-24: the project names the image)
- **AC7** On GitHub, when no image is named, a step that would run tests stops before the team does
  any work and says what to set. The harness never runs the tests outside a container instead.
  (ADR 0011; failure case)
- **AC8** When containers are not available, the image cannot be fetched or the install command
  fails, the step stops, says which of these happened and what to do, and gives no verdict on the
  tests. (failure case)
- **AC9** A test run that passes a limit is stopped and reported as that. It never counts as a test
  that failed for the right reason, or as proof of a fix. (failure case; spec 002 AC10)
- **AC10** The setup command and the setup guide ask for the image and suggest an official Python or
  Node one. The health check fails a project that has the harness's GitHub workflows and no image
  with a digest, naming the setting. (spec 003 AC11, AC19; owner, 2026-12-24)
- **AC11** The release notes mark this as a breaking change, give the upgrade steps, and say that
  tests needing the network or a service do not work on GitHub, and that the team's own commands can
  still read the keys until #221. (ADR 0001 section 7)
- **AC12** An automated check shows that a test run started by the harness cannot read a made-up key
  placed in the harness's settings, in its home folder or, on GitHub, in the running harness itself.
  (issue #218)

## Decisions

- ADR 0011, part 1: the project's code runs in a container without keys.
- Owner, 2026-12-24: test runs get an empty home folder on a computer too. ADR 0011 says only the
  keys change there, so the record that settles #221 also records this.
- Owner, 2026-12-24: each project names its own image; images published by the harness may come
  later.
- Owner, 2026-12-24: this spec covers #218 alone; #221 is specified after its trials.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Set made-up keys, put a marker file in the home folder, run a test that prints both | Neither is there |
| AC2 | On GitHub, run a test that opens a web page and lists the processes | The page fails; only the run's own processes show |
| AC3 | Let a test write a link where the report goes, and a settings file | `The test report was not read: it is not an ordinary file.` The settings file changes nothing |
| AC4 | Let the install command add a package, then run twice | The second run installs again |
| AC5 | Change the image in a pull request | The run uses the default branch's image |
| AC6 | Name `python:3.12` | `The test image "python:3.12" has no digest. Add @sha256:... to it in the project settings.` |
| AC7 | Remove the image and start the tests step on GitHub | `No test image is set. Name one in the project settings; the setup guide says how.` No team run starts |
| AC8 | Let the install command exit with an error | `The install command failed, so no test was run. Fix the command in the project settings.` |
| AC9 | Let a test sleep for longer than the limit | `The test run was stopped after 10 minutes.` The check does not pass |
| AC10 | Run the health check with no image | It fails and names the setting |
| AC11 | Read the release notes | The four things are there |
| AC12 | Read the automated checks of the harness | The made-up key check is there and passes |
