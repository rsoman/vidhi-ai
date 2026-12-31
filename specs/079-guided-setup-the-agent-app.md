# 079: One guided setup command, the agent App

- **Status:** approved (owner, PR #356)
- **Owner:** Claude-generated
- **Phase:** v0.4.0 (milestone 3 on GitHub, issue #323, part 3 of 3)
- **Technical plan:** `docs/plans/079-guided-setup-the-agent-app.md` (written by the engineer after
  the ACs are approved)
- **Plan review:** needed
- **Source:** issue #323 and the owner's decisions of 30 and 31 Dec 2026. The third of three specs of
  that issue, after specs 077 and 078. Changes spec 003 AC17: the guided setup may save the agent
  App's key file on the owner's computer.

## Goal

The owner gets a working agent App for the project in a few clicks: GitHub opens with the settings
filled in, the key is kept outside every repository, and the App is installed and checked. An App the
owner already has is reused.

## Words this spec adds

None. Agent App is in the glossary.

## Out of scope

- The guided run (spec 077) and the repository (spec 078).
- Adding the agent App's key as a GitHub secret: the owner does it (issue #323 Not included).
- Changing the permissions of an App the owner already has.
- More than one agent App in use on one computer.

## Journeys

1. The owner has no agent App. GitHub's page for a new App opens with the name, permissions and
   settings filled in. The owner clicks Create. The guided setup saves the key outside every
   repository and notes the App ID.
2. It opens the App's install page. The owner clicks Install and the guided setup checks that the App
   is installed on the repository.
3. On a second project it names the App the owner already has and offers to use it. The owner says
   yes, installs it on the new repository, and no new App is made.

## Assumptions

- GitHub lets one App have several private keys at the same time
  ([GitHub: private keys](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/managing-private-keys-for-github-apps)).
- GitHub lets a program on the owner's computer register an App from a filled-in description and get
  its key back
  ([GitHub: registering from a manifest](https://docs.github.com/en/apps/sharing-github-apps/registering-a-github-app-from-a-manifest)).
  This has not been tried. If it does not work, AC7 is what the owner gets.
- The permissions are those of the setup guide's Step 2.

## Acceptance criteria

- **AC1** When neither the computer nor the project has an agent App, the guided setup opens GitHub's page to create one, on the
  account that owns the repository, with its name, permissions and settings filled in, and the owner
  only confirms. (issue #323, the agent App is created with its permissions filled in)
- **AC2** The filled-in App asks for exactly the permissions the setup guide lists, has no webhook and
  can be installed only on the account that owns it. (setup guide Step 2; spec 003 AC2)
- **AC3** The App's private key is saved outside every repository, readable only by the owner where
  the system allows it, and its path and the App ID are set for the owner's user. No key or other
  secret GitHub returns is shown, logged, sent to a chat or committed, and none that the harness does
  not use is kept. (issue #323, no key in a chat; spec 003 AC3, AC17)
- **AC4** The guided setup opens the page that installs the App on this repository, and after the
  owner installs it, checks that it is installed there. (issue #323, each step is checked)
- **AC5** When an agent App is already set up on the computer, the guided setup names it and offers to
  use it for this project instead of creating another. (issue #323, reuse)
- **AC6** When a reused App lacks a permission the harness needs, the guided setup names it and where
  to add and accept it, and goes no further until it is there. (edge case)
- **AC7** When the App is not created, because GitHub refuses, the page is closed or the owner stops,
  the guided setup says so, saves nothing and gives the manual steps with the values to copy. (failure
  case)
- **AC8** When a key for the App is already saved, the guided setup checks that it works and uses it,
  and creates no second App. A saved key GitHub refuses is named, with how to make a new one for the
  same App. (issue #323, running it again)
- **AC9** The guided setup never replaces the computer's agent App on its own, also when the
  repository belongs to another account than the App. If a new App is needed or wanted, it says that
  this computer's other projects will use it, that they need it installed, and that projects of
  another account will stop working from this computer, and goes on only on a separate yes. (edge
  case: one setting for the whole computer)
- **AC10** When the project already names an agent App and this computer has no key for it, such as
  on a second computer, the guided setup creates no App: it names the App, says how to make another
  key for it or copy the key file, and checks the key before going on. Keys on other computers and on
  GitHub keep working. (issue #323, running it again)

## Decisions

- One agent App per computer is the normal case, because the computer holds one key path and one App
  ID for all projects, as today's guide sets them.
- The key is saved in `.vidhi` in the owner's home folder, as the guide suggests, and the path is
  shown before saving.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Run the guided setup with no agent App set up | The browser opens GitHub's new App page with the name and permissions filled in |
| AC2 | Read the filled-in App | Contents, issues and pull requests read and write; checks and actions read; workflows no access; no webhook; only on this account |
| AC3 | Create the App; read the key folder, the user's settings and the output | The key file is outside every repository, its path and the App ID are set, and no secret was printed |
| AC4 | Say done after installing, then say done without installing | "Agent App <slug> is installed on <repository>." Then: "Agent App <slug> is not installed on <repository>. Install it at <page>." |
| AC5 | Run the guided setup in a second project | "You have the agent App <slug>. Use it for this project? [yes/no]" |
| AC6 | Reuse an App without the Issues permission | "Agent App <slug> lacks: Issues (read and write). Add it at <page>, accept it, then say done." |
| AC7 | Close the GitHub page without creating the App, then say stop | "The agent App was not created. Nothing was saved. To create it by hand, use these values: <values>." |
| AC8 | Run again after the key is saved; then delete that key on GitHub and run again | "Done: agent App key." Then: "GitHub refused the saved key of <slug>. Make a new one at <page> and save it at <path>." |
| AC9 | Answer no to using the existing App, or run it on a repository of another account | "Your other projects on this computer will use the new App. Install it on each. Projects of another account will stop working from this computer. Create a new App? [yes/no]" and nothing changes on no |
| AC10 | Run it on a second computer for a project that names an agent App | "This project uses the agent App <slug> and this computer has no key for it. Make a new key at <page>, or copy the key file, and save it at <path>." and no new App page opens |
