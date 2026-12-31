# 078: One guided setup command, the repository and the setup pull request

- **Status:** approved (owner, PR #356)
- **Owner:** Claude-generated
- **Phase:** v0.4.0 (milestone 3 on GitHub, issue #323, part 2 of 3)
- **Technical plan:** `docs/plans/078-guided-setup-the-repository.md` (written by the engineer after
  the ACs are approved)
- **Plan review:** needed
- **Source:** issue #323 and the owner's decisions of 30 and 31 Dec 2026. The second of three specs of
  that issue, after spec 077. Changes spec 003 AC8 (no stack question in an empty folder), AC12 (an
  empty folder is no longer refused) and AC19 (an unprotected private repository the owner chose is a
  note).

## Goal

The guided setup starts from wherever the project is (an empty folder, code only on the owner's
computer, or a GitHub repository) and ends with the harness's files on GitHub, without ever
publishing a secret it can find.

## Words this spec adds

- **Starting point:** where the project is when the guided setup starts: an empty folder, code that
  is not on GitHub yet, or a repository on GitHub.
- **Setup pull request:** the pull request that brings the harness's files to the default branch.
- **Secret search:** the look, before anything is published, through every commit that would become
  visible for keys and tokens.

## Out of scope

- The guided run itself (spec 077) and the agent App (spec 079).
- Hosts other than GitHub, beyond stopping with a message.
- Secrets already in a public repository: they are published, and only replacing the key helps.
- Rewriting the owner's history for them.
- What else goes into the setup pull request (issue #270).

## Journeys

1. In an empty folder the owner starts the guided setup. It creates the Git repository, asks for the
   GitHub repository's name, says it will be private and creates it on the owner's yes. It asks
   nothing about the tech stack. The first push holds the harness's files.
2. In a folder with code that is not on GitHub, it finds a key that an earlier commit added and a
   later one deleted. It names the commit, file and line and pushes nothing. The owner replaces the
   key and rewrites the commit, or confirms that the line is not a live key. It then says what will
   be pushed, pushes on the owner's yes, and opens the setup pull request.
3. On a project already on GitHub, it puts the setup changes on a branch, opens the setup pull request
   and says that the owner reviews and merges it.

## Assumptions

- "Private unless the owner says otherwise" is about repositories the guided setup creates. It never
  changes an existing repository's visibility unless the owner chooses that in AC8.
- On a free GitHub plan, a private repository has no branch rules and no environment secrets
  ([GitHub: rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository),
  [GitHub: environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)).

## Acceptance criteria

- **AC1** In an empty folder, the guided setup creates the Git repository, and creates the GitHub
  repository only on the owner's yes. Its first push holds the harness's files. A GitHub repository
  with no commits is treated the same way. (issue #323, empty folder)
- **AC2** For code that is not on GitHub, the secret search runs before anything is created on GitHub,
  through every commit that would be pushed. A folder with no Git repository gets one, and code with
  no commits yet is searched first and then committed on the owner's yes, both without the files the
  project ignores. A file that usually holds secrets, such as `.env` or a key file, counts as a
  finding. (issue #323, code only on the owner's computer; owner, 30 Dec 2026)
- **AC3** While there is a finding, the guided setup names its commit, file, line and kind, never the
  value, and pushes and creates nothing. The owner goes on either by taking it out of the history, or
  by confirming that one named finding is not a live key, one finding at a time. The confirmation is
  the owner's own answer at that moment and cannot be given in advance. (issue #323, it pushes nothing
  while it finds one)
- **AC4** With no finding left, and before the first push, the guided setup says that the search knows
  only some kinds of secret, which branch and how many commits will go to GitHub, which work is not
  committed and so stays on the computer, and that a push cannot be taken back. It creates the
  repository and pushes that branch only on the owner's yes, given at that moment and not in advance.
  (issue #323, pushes on the owner's yes)
- **AC5** The owner chooses the new repository's name; the guided setup never makes one up. It is
  private unless the owner asks for public, which takes the secret search, a statement that every
  commit becomes visible to anyone and cannot be taken back, and a separate yes. (issue #323, the
  name and private)
- **AC6** When GitHub refuses the name, the repository or the push, the guided setup shows GitHub's
  reason and what to do, and running it again carries on without creating a second repository.
  (failure case)
- **AC7** When the project's remote is on another host, such as GitLab or Bitbucket, the guided setup
  stops before any change and says that only GitHub is supported. (issue #323, another host)
- **AC8** For a repository with code on GitHub, including one just pushed, the guided setup builds the
  setup changes on a new branch from the default branch as it is on GitHub, never from files on the
  computer, searches them for secrets and opens the setup pull request, which the owner reviews and
  merges. The owner's uncommitted and unpushed work is left as it was. Run again, it points to the
  open pull request instead of opening another. (issue #323, existing project)
- **AC9** For a private repository on a free GitHub plan, the guided setup says that branch rules and
  the weekly metrics will not work there, and lets the owner choose: make it public, keep it private
  without them, or move to a paid plan. Before making it public, the secret search covers every
  branch and tag as GitHub has them; a key found there must be replaced, because it is already stored
  on GitHub. The owner is told that issues, pull requests and run logs become visible too, and it
  turns public only on a separate yes. (issue #323, private repository on a free plan)
- **AC10** When the owner keeps it private without protection, the guided setup skips the steps that
  cannot work there, and it and the GitHub health check say every time that changes can reach the
  default branch without the required checks. The health check shows the branch rules, required checks
  and weekly metrics as notes and does not fail on them. (issue #323, private repository on a free
  plan)
- **AC11** In an empty folder, the guided setup asks nothing about the tech stack, languages or test
  tools, and says that they are chosen after the requirements. (issue #323, no tech stack)
- **AC12** A new project set up without a tech stack can run the team's first steps, the issue
  interview and the spec, on GitHub and on the computer: setup writes a general default test image,
  which is changed once the stack is chosen. (issue #323, works for a new project; spec 063 AC11)

## Decisions

- The search covers every commit that would be pushed, not only today's files, because a push uploads
  the whole history.
- Only the current branch is pushed. The others are named and stay on the computer, so nothing is
  published that the owner did not choose.
- A finding can be confirmed as not live, because example keys in tests would otherwise force the
  owner to rewrite history. The confirmation names one finding at a time.
- An empty folder gets no setup pull request: there is no code to review and no branch to protect yet.
- A repository that is on GitHub but has local commits not pushed is treated as on GitHub. The setup
  branch starts from GitHub's default branch, and the guided setup says the local commits are not there.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Start in an empty folder, give the name `notes-app`, say yes | A Git repository, then "Create the private GitHub repository <owner>/notes-app? [yes/no]"; after yes its first commit holds only the harness's files |
| AC2 | Start in a folder with no Git repository, with an ignored `node_modules` and a `.env` that is not ignored | `.env` is named as a finding before any commit; once it is ignored, the commit leaves it and `node_modules` out |
| AC3 | A commit added a key to `settings.py` and a later one deleted it | "Secret found: <kind> at settings.py line 12 in commit <id>. Nothing was pushed. Remove it from the history, or confirm it is not a live key." and no repository on GitHub |
| AC4 | Clear the findings with a second branch and an uncommitted file present; answer no | "The search finds only some kinds of secret. Ready to push branch main, 37 commits. Not pushed: branch dev, 1 uncommitted file. A push cannot be taken back. Push? [yes/no]"; after no, nothing is created or pushed |
| AC5 | Give the name `notes-app` and no visibility; in another folder ask for public | First it is private. Second: "A public repository shows every commit to anyone, and this cannot be taken back. Create it public? [yes/no]" |
| AC6 | Give a name that exists; separately, make the push fail | "GitHub refused the name `notes-app`: <reason>. Choose another name." Then: the reason and what to do, and the next run pushes to the same repository |
| AC7 | Start in a folder whose remote is on GitLab | "Only GitHub is supported. This project's remote is on gitlab.com." before any change |
| AC8 | Start in a clone with an uncommitted change in `.claude/settings.json`; run it again | A branch and a pull request with only the setup changes to GitHub's copy, "Review and merge the setup pull request: <address>.", the change still uncommitted; the second run names the same pull request |
| AC9 | Start on a private repository of a free account; choose public while a branch on GitHub holds a key | "Branch rules and the weekly metrics do not work on a private repository on a free plan. Choose: public, private without them, or a paid plan." then the finding, "Replace this key first.", and the repository stays private |
| AC10 | Choose private without them; run the health check | "Note: the default branch is not protected, so changes can reach it without the required checks." and no check fails for the rules, required checks or metrics |
| AC11 | Go through the guided setup in an empty folder | No question about stack, languages or test tools; "Stack: not set yet. It is chosen after the requirements." |
| AC12 | In that new project, run the health check, then the issue interview and the spec step | The health check passes on the files; both steps run |
