# 004: Independent review runs on GitHub

- **Status:** draft (awaiting the owner's approval of the ACs)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub: everything before Vaikhari adopts the harness)
- **Technical plan:** `docs/plans/004-review-on-github.md` (written after the ACs are approved)
- **Source:** issue #19, ADR 0001 sections 5 and 8, spec 001 AC17 and AC23, spec 002 AC14, AC16
  and AC44.

## Goal

Every pull request in a project gets the harness's independent review on GitHub without anyone
starting it by hand, under the project's pinned harness version and with the same rules and
safety limits as a review started on the owner's computer. A project gets this by adding one small
caller file, not its own copy of the review, which is what lets Vaikhari drop its own review
workflow when it adopts the harness.

## Who it is for

- **The owner**, who wants every PR reviewed before reading it, and who pays for the review out of
  their Claude subscription.
- **A project adopting the harness**, starting with Vaikhari, which today keeps its own review
  workflow.

## Out of scope

- Running the rest of the pipeline from GitHub (issue #20). Only the review step runs here.
- QA, the test review and the fix loop on GitHub (issue #20).
- Reviews on an API key or another model provider (issue #8).
- What the review checks and how findings are judged: unchanged from spec 002 AC14, AC16 and AC19.
- Reviewing changes to vidhi-ai itself: the harness does not run on its own repository until the
  MVP (CLAUDE.md).

## Journeys

1. **A PR is ready.** Someone opens a pull request that is not a draft, or marks a draft ready.
   Within minutes the review appears on the PR under the team's own identity: a summary, findings
   with ids and confidence, inline comments, and the findings record updated.
2. **Ask for another look.** After new commits, the owner adds the re-review label. The review
   looks only at what changed since the last review and says which earlier findings are resolved.
3. **Something is missing.** A project that has not added a setting the review needs sees the run
   fail before any Claude work, with a message naming the setting. Nothing is posted on the PR
   except that note.
4. **Switch it off.** The owner turns automatic review off with one setting, for example while the
   subscription is close to its limit, and turns it back on later. Reviews by hand still work.

## Assumptions

- Reviews run on the owner's Claude subscription, as reviews on the owner's computer do (ADR 0001
  section 6). Each review uses part of the shared subscription limits; the owner accepts that
  cost for every non-draft PR.
- New commits on a PR do not start a review by themselves; the owner asks with the label. This
  keeps a push-heavy PR from using several reviews' worth of the limits. Say at the AC gate if every
  push should be reviewed instead.

## Acceptance criteria

Sources: issue #19, ADR 0001 sections 5 and 8, the specs named in each line. Questions for the
owner are marked **Owner decision** with the recommended answer written into the AC.

### When a review runs

- **AC1** A review starts on its own when a pull request is opened as ready for review, when a draft
  is marked ready, and when the re-review label is added. It does not start for a draft, for new
  commits alone, or for a closed or merged PR. (issue #19, ADR 0001 section 5)
- **AC2** A review covers every pull request in the project, built by the team or by a person, as
  spec 001 AC23 asks of the harness's own work. (spec 001 AC23)
- **AC3** A second request for the same PR while a review of it is running waits for that review
  to finish and then runs, so two reviews never write the same findings record at once. Reviews of
  different PRs do not wait for each other. (spec 002 AC22: one record that only the harness
  changes)
- **AC4** When a review asked for with the re-review label starts, the label is taken off, so the
  owner can add it again later to ask for one more review. (edge case: GitHub cannot add a label
  that is already there)
- **AC5** One project setting turns automatic review off and on. While it is off, no review starts
  on its own and no Claude work is done; a review started by hand still runs. (Owner decision,
  recommended: matches the off switch of spec 002 AC30)

### Who it runs for

- **AC6** A pull request from a fork gets no review run and no Claude work. The PR gets one note
  saying that reviews run only for branches in the project's own repository, and what the owner can
  do instead. (public repositories: anyone can open a PR, and a fork's PR must not spend the owner's
  subscription or receive the project's secrets)
- **AC7** Adding the re-review label starts a review only when a person with the right to add labels
  in the repository adds it. The team's own identity adding it starts nothing. (edge case: the team
  must not be able to start its own reviews in a loop)

### How it runs

- **AC8** The review on GitHub runs the same review step, with the same rules, safety limits, turn
  cap and model as one the owner starts on their computer. It never runs Claude outside the
  harness's own step runner. (ADR 0001 section 5, spec 001 AC29 and AC30)
- **AC9** The review uses exactly the harness version the project pins. A project that pins two
  different versions in its files has its review refused, naming each place and version, before
  any Claude work. (spec 001 AC2, AC3, AC17)
- **AC10** Everything the review posts shows under the team's own identity, never the owner's, and
  can never count as an approval. (spec 001 AC13, ADR 0001 section 6)
- **AC11** The review can read the pull request and post comments, findings and its run record.
  It cannot push commits, change labels other than the re-review label, change files, approve or
  merge. (spec 002 AC24, AC29)
- **AC12** A review that runs past its time limit or turn cap stops, records nothing as findings,
  and leaves one note on the PR saying it did not finish and how to ask again. (edge case)
- **AC13** A review the harness itself refuses, for example because the PR is closed by the time it
  starts, posts the refusal's reason as a note and runs no Claude work. (spec 002 AC27)

### Setup and failure

- **AC14** When a secret or setting the review needs is missing, the run fails before any Claude
  work, names each missing secret or setting, and never prints a secret's value. (spec 001 AC4,
  AC28)
- **AC15** When GitHub refuses the team's access or Claude refuses the subscription token, the run
  fails with a message naming which of the two failed. Findings already recorded on the PR stay as
  they were. (edge case)
- **AC16** A project adds automatic review with one small caller file and the settings the setup
  guide lists for this version. The caller holds no review logic, rules or prompts. The release
  that ships this workflow adds those settings to the setup guide (spec 003 AC4) and its upgrade
  notes. (ADR 0001 sections 5 and 7, spec 001 AC1, spec 003 AC3 and AC4)

### Records

- **AC17** Every review run on GitHub posts the same run record as a run on the owner's computer,
  and the record says it ran on GitHub, with a link to the run. (spec 002 AC31, AC43)
- **AC18** **Owner decision.** A run on GitHub keeps its masked transcript only when the project's
  repository is private, for 90 days, readable only by people with access to that repository. In a
  public repository the transcript is not kept, and the run record says so and why. (spec 002 AC44;
  public repositories make every saved run file downloadable by any signed-in GitHub user, see
  Decisions)

## Decisions

- ADR 0001 section 5: reusable `review.yml`, called from a thin caller, inputs and secrets passed by
  name, every Claude run through `harness-step`.
- ADR 0001 section 8: Vaikhari replaces its own review workflow with a caller of this one.
- ADR 0003, section on ADR 0001 section 5: test-guard inputs; this spec follows the same shape.
- Spec 003 (draft, PR #29) AC3: a secret goes to GitHub only when a workflow of the version in use
  needs it. This workflow is the first that does: it needs the Claude subscription token and the
  agent App's private key as GitHub secrets.
- **Owner decision needed on AC18.** GitHub's documentation says "People who are signed into GitHub
  and have read access to a repository can download workflow artifacts"
  (https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts). In
  a public repository every signed-in user has read access, so a transcript saved with the run
  would be public. Vaikhari and vidhi-ai are both public. Options: (a) as written: keep transcripts
  only for private repositories; (b) never keep transcripts from GitHub runs, everywhere; (c) keep
  them everywhere in encrypted form that only the owner can open, which needs a new tool and an
  ADR. Recommended (a): spec 002 AC44 keeps working for private projects, and public ones never
  publish a transcript. It amends spec 002 AC44 for public repositories.
- **Owner decision needed on AC5.** Recommended yes: an off switch protects the subscription
  limits and mirrors spec 002 AC30.
