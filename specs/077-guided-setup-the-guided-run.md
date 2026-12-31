# 077: One guided setup command, the guided run

- **Status:** approved (owner, PR #356)
- **Owner:** Claude-generated
- **Phase:** v0.4.0 (milestone 3 on GitHub, issue #323, part 1 of 3)
- **Technical plan:** `docs/plans/077-guided-setup-the-guided-run.md` (written by the engineer after
  the ACs are approved)
- **Plan review:** needed
- **Source:** issue #323 and the owner's decisions recorded in it (30 Dec 2026: both a terminal and a
  Claude Code way to start it; secrets stay manual). The first of three specs of that issue; spec 078
  is the repository and the setup pull request, spec 079 the agent App. Changes the order of the
  setup guide of spec 003 AC1.

## Goal

An owner sets up a computer and a project by running one command and following it, instead of
working through the setup guide by hand. A step missed or done wrongly is caught at once, not in a
later team run.

## Words this spec adds

- **Guided setup:** the one command, started as `vidhi init` in a terminal or `/vidhi:init` in Claude
  Code, that runs the setup steps in order.
- **Setup step:** one item of the guided setup, such as a tool, a sign-in, the project's files or a
  GitHub setting.
- **Owner action:** a setup step only the owner can do, such as adding a secret or approving a
  sign-in in the browser.

## Out of scope

- Where the repository comes from and the setup pull request (spec 078).
- Creating, reusing and installing the agent App (spec 079). Until then these stay owner actions.
- Setting GitHub secrets for the owner (issue #323 Not included).
- Checking that the secrets' values work (issue #324).
- The project's tests, test image and test commands (issues #268, #321, #322, #326).
- Removing an earlier AI setup and old required checks (issues #270, #263).
- The full next-step guide (issue #347); AC10 gives only the first next step.
- Running the first team run.

## Journeys

1. On a new computer the owner copies one line from the guide. It installs what the harness needs and
   starts the guided setup in the project folder.
2. The guided setup checks each step. It skips what is done, does what it safely can on the owner's
   yes, and for each owner action shows the exact command or page, waits, then checks the result.
3. The owner stops halfway and starts it again the next day. It skips what is done and carries on.
4. Another day the owner starts `/vidhi:init` in Claude Code instead. It runs the same steps in the
   same order and reaches the same result.

## Assumptions

- To carry on from another computer, the owner first clones the repository there. Code that was never
  pushed is only on the first computer. Tools, sign-ins and the computer's variables are set up again
  on each computer.
- The setup steps are those of today's setup guide, Steps 1 to 7, in that order, plus what specs 078
  and 079 add. The repository step comes before the agent App, because the App belongs to the
  repository's account. The issue says the command "does the same things in the same order".
- Inside Claude Code the plugin is already installed, so the guide's first step for that way is
  installing the plugin (issue #323 Technical notes).

## Acceptance criteria

- **AC1** The owner can start the guided setup as `vidhi init` in a terminal or as `/vidhi:init` in
  Claude Code. Both run the same setup steps in the same order and leave the same result. (issue
  #323, both ways give the same result)
- **AC2** Before each setup step, the guided setup checks whether it is already done, and shows a done
  step as done and skips it, so running it again carries on from the first step not done. In a project
  that names another harness version it changes nothing and says how to move the project. What is done
  is read from the project, GitHub and this computer, never from a saved progress record, so it also
  carries on from another computer or folder, where an open setup pull request counts as the project's
  files. (issue #323, running it again; spec 013)
- **AC3** A step the guided setup can do safely, such as writing the project's files, applying a
  GitHub setting or setting a variable on the computer, is shown first and done only on the owner's
  yes. In Claude Code that yes is the owner's own answer, never one given for them. (issue #323, what
  should happen; spec 003 AC9, AC15)
- **AC4** For each owner action, the guided setup shows the exact command to run or the page to open
  and what to do there, then waits for the owner to say it is done. (issue #323, each thing the owner
  must do)
- **AC5** Each step is checked before the next one starts. When a check fails, the guided setup says
  what is wrong and what to do, and goes no further until it passes or the owner stops. Two kinds of
  step do not hold it up and are listed at the end: one the project cannot finish yet, such as naming
  its own test check before it has tests, and one nothing can check, such as the Actions policy of a
  public repository, which the owner confirms. (issue #323, each step is checked; spec 035 AC9)
- **AC6** A tool the harness needs that is missing or too old, such as Claude Code, `uv`, `git` or
  GitHub's command-line tool, is named with the exact command that installs it on this computer.
  (issue #323, what should happen)
- **AC7** A sign-in the harness needs, to GitHub or to Claude, that is missing is started by the
  guided setup in a terminal, or shown as the exact command to run in one, and the owner approves it
  in the browser. (issue #323, what should happen)
- **AC8** No key or token is ever typed into the guided setup or into a chat, and the guided setup
  never runs a command that prints one. For each secret it says where it goes and what goes in it,
  asking first whether the project uses a Claude subscription or an API key. The owner adds it in
  their own terminal or on GitHub, and the guided setup checks by name that it is there. (issue #323,
  secrets are added by the owner; spec 003 AC17; spec 060 AC10)
- **AC9** On a computer with nothing installed for the harness, not even Git, one line copied from the
  setup guide installs `uv`, sets up the `vidhi` command for later use and starts the guided setup.
  A line for Windows and a line for macOS and Linux are given. (issue #323, one line)
- **AC10** The guided setup ends by saying what it did, what is left for the owner and the next step:
  for existing code, to describe what exists; for a new project, to say what to build in a first
  issue. (issue #323, it ends by saying what to do next)
- **AC11** The setup guide starts with the guided setup and keeps each step's manual way. For the
  Claude Code way it says first how to install the plugin. (issue #323, the setup guide points to it
  first)
- **AC12** When the owner stops the guided setup, it ends with a short message that says what was
  done, and nothing done is undone. (edge case; spec 003 AC18)

## Decisions

- The issue needs more than 12 criteria, so it is split in three specs that each ship alone, built in
  order: 077, then 078, then 079.
- Today's setup command keeps working on its own.
- The one line installs only `uv` and what it brings. Other tools are named with their install
  command, because installing them differs per system and needs the owner's rights.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Run `vidhi init` in one new project and `/vidhi:init` in another, with the same answers | The same steps in the same order, and the same files and GitHub settings |
| AC2 | Stop after the project's files are written and run it again; run it in a clone on a second computer while the setup pull request is open; then run it in a project that names an older version | "Done: project files." and it goes on with the GitHub settings. On the second computer the files are not written again. Then: "This project uses vidhi <version>. Run `harness-move` to move it, then run `vidhi init` again." and nothing changes |
| AC3 | Reach the project's files step and answer no; in Claude Code, reach it and give no answer | The files are listed, nothing is written, and it says how to go on. In Claude Code nothing is written until the owner answers |
| AC4 | Reach an owner action, such as adding a secret | The exact page address or command, what to enter there, and "Say done when it is added." |
| AC5 | Say done without adding the secret; separately, run it in a project with no tests | "Not found: secret `VIDHI_AGENT_KEY`. Add it at <page>, then say done." and it does not go on. In the second: "Left to do: name your test check in `required_checks`." and it goes on |
| AC6 | Run it on a computer without GitHub's command-line tool | "Missing: gh. Install it with: <command for this system>." |
| AC7 | Run it on a computer not signed in to GitHub | "Not signed in to GitHub." then the sign-in starts, or the command `gh auth login` is shown; after approval, "Done: GitHub sign-in." |
| AC8 | A reader checks every question and every command of both ways of starting it | No question asks for a key or token, no command run by the guided setup prints one, and the subscription token command is shown for the owner to run |
| AC9 | On a clean Windows computer and a clean Linux computer without Git, paste the guide's line | `uv` is installed, the guided setup starts and names Git as missing; in a new terminal `vidhi init` works |
| AC10 | Finish it on an existing project and on a new one | What was done, what is left, and "Next: describe what exists." or "Next: open an issue that says what to build." |
| AC11 | A reader checks the setup guide | Its first step is the guided setup, with the plugin install for the Claude Code way, and each later step still has its manual way |
| AC12 | Press Ctrl+C during the GitHub settings | "Stopped. Done: <steps>." with no error trace; the done steps stay done |
