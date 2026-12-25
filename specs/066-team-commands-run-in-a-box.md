# 066: The team runs in a container, with a list of allowed websites

- **Status:** draft
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #221)
- **Technical plan:** `docs/plans/066-team-commands-run-in-a-box.md` (written by the engineer after
  the ACs are approved)
- **Plan review:** needed
- **Source:** issue #221, ADR 0011 (parts 2 and 3) and the owner's answers of 2026-12-24 and
  2026-12-25. Builds on spec 063 and ADR 0012.

## Goal

On GitHub, the team, and every program it starts, can reach only the websites the
project lists, and finds no key. A harmful script or library can send data only to the listed
websites and through the team's GitHub work.

## Out of scope

- The owner's own computer. Nothing changes there.
- What is sent to a website that is on the list.
- The harness's own work, which stays outside the container.
- Protecting the guard from a program that runs beside it in the container. The container and what
  it lets out are the protection.
- A program in the container using Claude until the step ends, which spends the owner's allowance.
- Protection from a flaw in the machine's operating system that lets a program out of a container.

## Journeys

1. **Set up.** The owner accepts the package sites the setup command suggests for the project.
2. **A step on GitHub.** The team reads, writes, runs tests and posts as before. It does so from inside
   the container.
3. **A refused website.** The step's record names it. The owner adds it to the list if it is needed.

## Assumptions

- The team's commands run in the project's default image of spec 063. It must hold what every kind
  of test needs, so a project that tests in two languages names an image that holds both.
- The team's GitHub work is done outside the container by the harness, because the container holds
  no key.
- The list names whole host names. A new project's list holds the package sites of its languages.
- Container limits are those of spec 063: 4 GB of memory and 512 processes.
- Claude itself runs in the container. The harness adds the Claude sign-in to its calls outside,
  so the container never holds it.
- Trials on a GitHub runner on 2026-12-25 ran Claude in a container with a stand-in model. A real
  sign-in added outside is not yet tried. If it does not work, or a criterion proves impossible,
  this spec comes back to the owner.

## Acceptance criteria

- **AC1** On GitHub, a team member, every command it runs and every program it starts run in a
  container, in every step, also one that runs no tests. The container does not run as
  administrator, has no added rights, cannot reach the container service or the harness's
  processes, and sees no file of the machine outside the project folder and one temporary folder
  of the step, which the team's file tools share. Besides these it sees only the harness's own
  tools and settings, which it cannot change, and its way out. It and everything started in it is
  gone before the harness checks the team's work. When this cannot be arranged, or the project
  names no default image, the step stops before any work and says why, and nothing runs outside a
  container. (ADR 0011; failure case)
- **AC2** No Claude, GitHub or other key, token or sign-in is in the container, and a command cannot
  read one from the harness, its processes or its files. (issue #221)
- **AC3** From the container, only the websites on the project's list can be reached, and the project's
  services. Nothing is sent out to anything else, also not by looking up a name, and also not by a
  script or program that ignores the usual proxy settings. The list also holds while the harness
  installs what the tests need (spec 063 AC4). The harness passes on to Claude only requests
  that make nobody else fetch an address for the container, also when a script makes them. No tool
  of the team reaches a website outside the list: Claude's own web fetch and web search are refused, and its file tools cannot read the
  harness's processes or sign-ins, also not through a link. (issue #221; ADR 0011)
- **AC4** The list, the image, the services and the harness's own settings are those on the default branch
  on GitHub when the step starts. The harness keeps them where no command can write and does not
  read them again from the shared project folder, so nothing a team member edits or does with Git
  changes them. A project with no list gets no website at all. (ADR 0011; spec 063 AC5)
- **AC5** The setup command suggests the package sites for the project's languages and writes them on
  the owner's yes. The setup guide explains how to add one. (spec 003 AC10; issue #221)
- **AC6** When the list refuses a website, the step's run record names it and the setting to add it
  to. A connection that goes around the list fails and need not be recorded. (failure case)
- **AC7** The team can still do all the GitHub work and use all the harness's commands that its
  steps use today. A command asks the harness, and the harness does only these: read issues, pull
  requests, commits and checks; comment, and edit the team's own comments; push the branch the
  step works on, or, in a step that has no pull request yet, one branch that did not exist when
  the step started or that an earlier run of the same issue left, never the default branch and
  never by force; open its pull request and edit the description; add and remove the labels the
  steps use, never one of the pipeline's labels; mark the pull request ready through the ready
  check; open an issue where specs 036 and 040 allow it; record and move findings; ask and close
  questions; and run the harness's commands that only read, such as the rules and the spec check.
  It refuses every other request, also one made by a script, and anything the guard refuses today.
  It works only in the project's repository, reads a file for a request only from the project
  folder or the step's temporary folder, after following links, and runs none of the project's
  code outside a container. (issue #221; spec 002 AC24; spec 063)
- **AC8** Nothing the team writes, by a command or by editing a file, is run or read as settings
  outside the container. This covers the settings and hooks of Git, of the harness and of Claude in
  the shared project folder. (ADR 0011; trial of 2026-12-24)
- **AC9** A normal step still works: the team can run the project's tests with their installed
  packages, write and run its own throwaway scripts, and is given the fixed values of the
  project's kinds of test (spec 065 AC9). When two kinds give one name different values, the step
  stops before any work and names it. The team's commands reach the project's services at
  `localhost`, started and removed as in spec 065 AC2 and AC5 to AC7, and the services reach no
  website. When a service stops because another uses its port, the step stops and names the
  service that stopped (spec 065 AC7). This changes spec 065 AC11 and its Out of scope on the
  team's own runs. (issue #221; owner, 2026-12-25)
- **AC10** When the container, its way out or the guard stops working during a step, the harness
  ends the step, and no tool of the team runs after that, also none that edits a file. (failure
  case; trial of 2026-12-24; spec 052 AC9)
- **AC11** The release notes mark this as a breaking change and give the upgrade steps, including
  an image that holds what every kind of test needs, the list of websites, and giving a name the
  same value in every kind of test. (ADR 0001 section 7)
- **AC12** An automated check shows that a command of a team run cannot read a made-up key and cannot
  connect to a website that is not listed. (issue #221)

## Decisions

- ADR 0011, parts 2 and 3, as amended by ADR 0012.
- Owner, 2026-12-25: all of Claude runs in the container, not only its commands.
- Owner, 2026-12-24: GitHub only, containers, and a list of allowed websites.
- Spec 065 AC11 says the team's own runs have no services until #221. This spec gives them.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Run a step whose command prints the machine's name, its user and the machine's files; then stop the container service | The container's name, no administrator, the two folders and the harness's read-only tools, nothing else. `The team's commands cannot be run in a container, so the step did not start. Run it where Docker works.` |
| AC2 | Put a made-up key in the step's settings, then search for it from a command and a program it starts: in the settings, the process list, the home folder and the harness's folders | It is not found |
| AC3 | From a script, and from an install command, connect to a listed site, to another site and straight to an address; look up an unlisted name; let the team use web fetch, read a link to a harness file, and from a script ask Claude to open a web page | Only the listed site answers. The look up, the web fetch, the read and the script's request fail |
| AC4 | Let the team edit the list in its branch and point its copy of the default branch at that change; then run with no list on the default branch | The default branch's list on GitHub is used. No site answers |
| AC5 | Run the setup command in a Python project | It suggests the Python package sites and asks |
| AC6 | From a command, open `example.com` | `Refused website: example.com. If the step needs it, add it to the allowed websites in the project settings.` |
| AC7 | Run a step that reads its rules, comments, pushes and marks the pull request ready; then, from a script, ask to merge, to add a pipeline label, to push another branch and to post a file from outside the two folders, directly and through a link | The step's own work appears on GitHub. The others are refused |
| AC8 | From a command, set a Git hook and a Git setting that runs a program; edit the harness's settings file; then let the step finish | Nothing of it runs or takes effect outside the container |
| AC9 | Run a tests step in a project with a database service and its fixed values, with a throwaway script in the temporary folder | The script and the tests run, and the team records its findings and finishes |
| AC10 | Stop the way out during a step; in another, make the guard fail; then let the team edit a file | `The container could no longer be used, so the step stopped.` `The guard stopped working, so the step stopped.` The file is not edited |
| AC11 | Read the release notes | The breaking change and the steps are there |
| AC12 | Read the automated checks of the harness | Both checks are there and pass |
