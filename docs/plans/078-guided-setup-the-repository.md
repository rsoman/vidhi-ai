# Plan 078: The repository and the setup pull request, technical design

Technical plan for `specs/078-guided-setup-the-repository.md`. It builds on plan 077: a list of
setup steps, each with a state read from the real world, driven by the terminal or the chat.

## The problem

Plan 077 stops at "make a repository yourself" and "open the pull request yourself". The first is
where harm happens. Example: an owner added an API key to `settings.py`, deleted it a week later,
and now pushes the folder to GitHub. The key goes up with the history.

## How it works

The guided setup reads the **starting point** and shows only the steps that fit it.

The order of plan 077 changes to fit the starting point:

| Starting point | Order after tools, sign-ins and the `vidhi` command |
|---|---|
| empty folder | setup files in the folder, create the repository and push, agent App, GitHub settings, secrets |
| code not on GitHub | search, create and push, agent App, setup pull request, GitHub settings, secrets |
| repository on GitHub | agent App, setup pull request, GitHub settings, secrets |

```mermaid
flowchart TD
    S{what is in the folder} -- another host --> X[stop: only GitHub]
    S -- empty --> E[git init, write files, create repository, push]
    S -- code not on GitHub --> C[search every commit, or the staged files before a first commit] --> F{findings left?}
    F -- yes --> R[remove from history, or confirm each one] --> C
    F -- no --> P[say what will be pushed, ask, create, push] --> PR
    S -- repository on GitHub --> PR[setup branch from GitHub's copy, search it, open pull request]
```

- **Secret search.** It reads every commit of the branch to be pushed: added lines, commit messages,
  and file names that usually hold secrets. Code with no commits yet is staged in a throwaway index
  and searched there, and the first commit is exactly what was searched. Before making a repository public it first takes a
  throwaway full copy from GitHub (every branch, tag and pull request ref) and searches that.
- **What is pushed is what was searched.** The search and the push ignore Git's replacement objects.
  The push sends the searched commit by its id to one branch, with no tags, no submodules and no
  hooks. It uses the sign-in of GitHub's own tool and never stops at a password prompt. Pushing
  workflow files needs a permission that not every sign-in has, so the sign-in step checks for it and
  gives `gh auth refresh -s workflow`.
- **Confirmations are not saved.** The publish step asks about each finding, one question each, then
  what will be pushed, then the yes. The answers go with that one action. A stopped run asks again.
  A confirmation means "replaced, or never live", so a key that was replaced but is still in GitHub's
  history does not block making the repository public for ever.
- **One step writes, commits and opens.** For a repository with code, plan 077's two steps (project
  files, setup pull request) become one: the questions about stack, folders and images are answered,
  and the same action writes the files, commits, pushes and opens the pull request. So no answer has
  to be kept between calls.
- **The setup branch** is built in a temporary folder that holds GitHub's copy of the default branch.
  The owner's folder is never read for it and never changed. It is pushed as `vidhi-setup` and the
  pull request opened with the owner's sign-in. Later steps read the settings from that branch while
  the pull request is open, and from the default branch after the merge. This replaces plan 077's
  "check out that branch" on a second computer. A left over `vidhi-setup` branch with no open pull
  request is left alone and a new name is used.
- **Free plan.** The harness knows it from GitHub's own refusal of branch rules on a private
  repository, not from a guess about the plan. If the owner keeps it private, the setup pull request
  records `branch_rules = "off"` in the settings, so the question is not asked again. The health check
  shows notes whenever GitHub refuses for that reason.
- **New project.** Settings are written with no stack and no test folders, and with the general
  Python image and its digest, which holds Git.

## Approaches

For finding secrets:

**A. The harness's own patterns over `git log -p`.**
- You get: no new tool, and the same patterns everywhere.
- What can go wrong: a key of a kind not in the list is published.
- Wrong when: the project holds secrets of many vendors.

**B. Betterleaks, a scanning tool, reading what Git prints (chosen, ADR 0015).**
- You get: far more kinds of secret, installed with vidhi, so nothing is installed by hand.
- It adds: about 11 MB, a pinned dependency and more findings to confirm.
- What can go wrong: its new versions change behaviour, so the version is pinned. It is still not
  complete, and the command says so.
- Wrong when: setup must run on a Linux without glibc.

A was chosen first; on 31 December you chose a scanner.

For the setup branch:

**C. A temporary copy of GitHub's default branch (chosen)**, against **switching branches in the
owner's folder**. Switching is less code, but uncommitted work can block it, travel to the new
branch or be committed by mistake. The copy cannot do any of these. It costs one temporary folder.

## The choice

B and C. Given up: the search still misses some secrets, and the owner does not see the harness
files in their own folder until they pull.

## Design

- **Starting point** (core): from plain facts (empty, has Git, has commits, remote address) to one of
  the cases. Pure.
- **Secret search** (an adapter runs the scanner, a service joins its findings with the list of
  secret file names). The patterns in `core/secret_scan.py` stay for the check on a PR's lines.
- **Publish steps** and **setup branch** (services). The publish step keeps the questions and the
  summary; the secret check and the publisher are their own classes. The pull request step has a
  change builder and a publisher the same way. A yes counts for the files of a first commit and for
  the commit the pull request is built on. The branch builder takes a list of file changes
  made by `plan_files`, so it does not care what the files are.
- **GitHub** calls go through the existing `Gh` adapter; `git push` and the temporary copy go through
  the git adapter.

A repository with the chosen name that exists, is empty and is owned by the owner is taken as the one
from the last run, so a failed push can be run again. If it is public, the public warning, the search
and the separate yes happen first, as for a new public one.

## What could break it

| Change | What breaks | How likely, from | Handled |
|---|---|---|---|
| The old AI setup is removed in the same pull request | a builder that only adds | certain, issue #270 | yes, a change may also remove |
| GitHub rewords the free plan refusal | the choice is not offered; the ruleset is reported refused | possible | accepted; one place to change, the message is shown |
| A very large history | a slow search, or too much memory | possible in old projects | the history is read line by line |
| Keys inside files stored with Git LFS | not searched | unlikely | accepted and said in the message |
| Secrets in issues or run logs of a repository made public | published | possible | said in the message (spec 078 AC9), not searched |

## Promises

1. Nothing is created or pushed on GitHub while a finding is neither removed nor confirmed.
2. A found value is never printed.
3. The owner's working folder and branches are not changed for the setup pull request.
4. There is no flag that confirms a finding, a push or going public in the terminal.
5. Running again after any failure creates no second repository and no second pull request.
6. In chat mode the confirmations count only for the findings and commits that were shown.

## Changes

`core/starting_point.py`, `core/secret_scan.py` (file names that hold secrets), `adapters/git.py`
(history, temporary copy, push), `adapters/secret_scanner.py`, `services/guided_setup/` (publish and pull request steps),
`services/github_settings.py` (notes for a plan refusal), `core/project.py` (`branch_rules`), the
guide, `docs/system/`, product rows and the CHANGELOG. One new dependency, `betterleaks-cli`, pinned
(ADR 0015).

**Risk for you to accept:** in chat mode the owner's yes, the confirmations and the yes to "public"
reach the program through Claude. The permission prompt is the second check, and with prompts turned
off there is none. The stricter choice is to allow those three only in a terminal.

## Tests

With real Git repositories in temporary folders and a fake GitHub.

- AC1: an empty folder, and an empty GitHub repository.
- AC2, Promise 1: a key added and deleted, in a commit message, in a merge; `.env`; ignored files.
- AC3, Promise 1, Promise 2: remove, confirm one of two, confirm both; output holds no value.
- AC4, Promise 4: the summary with a second branch and an uncommitted file; no.
- AC5, Promise 4: private by default; public needs the search and its own yes.
- AC6, Promise 5: name taken; push fails, then run again.
- AC7: a remote on another host, and nothing changed.
- AC8, Promise 3, Promise 5: uncommitted settings stay; a second run; the branch holds only setup files.
- AC9: the plan refusal; public with a key on another branch.
- AC10: the health check notes and passes; the setting is recorded.
- AC11: an empty folder asks no stack, language or tool.
- AC12: the written settings pass the health check, and the interview and spec steps accept them.
- Promise 6: a commit added between showing and pushing is refused.

## Non-behavioural criteria

- [ ] Lint, format, types, import rules and tests pass in CI.
- [ ] At least 80% of changed lines covered.
