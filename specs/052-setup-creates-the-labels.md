# 052: Setup creates the labels the harness uses

- **Status:** approved (owner, PR #195); built (issue #169)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #169)
- **Technical plan:** `docs/plans/052-setup-creates-the-labels.md` (written by the engineer after
  the ACs are approved)
- **Plan review:** needed
- **Source:** issue #169. Extends the setup command and the health check of spec 003.

## Goal

A new project has every label the harness uses before the first step runs. An owner whose project
misses one is told so by the health check.

## Words this spec adds

- **Harness labels:** the labels that the harness sets, or that an approver sets to tell the harness
  something. AC1 lists them.

## Out of scope

- Renaming the harness labels per project.
- Removing labels the harness no longer uses.
- Area labels and other labels a project makes for itself.
- Steps that leave no result (spec 051).

## Journeys

1. The owner sets up a new project. Among the GitHub changes, the setup command lists the missing
   labels. The owner says yes, and they are there before the first issue is labelled `ready`.
2. The owner of an older project runs the health check. It names two missing labels and the command
   that creates them.
3. The harness's guard cannot start in a run. The step says so and is not taken for finished.

## Assumptions

- GitHub treats two labels that differ only in upper and lower case as the same label.
- An owner who may change the repository's settings may also create labels.

## Acceptance criteria

- **AC1** The harness labels are `ready`, `interview`, `onboarding`, `screens`, `re-review`,
  `feature`, `bug`, `follow-up`, `owner:ai`, `owner:human`, `ai:spec-review`, `ai:needs-human`,
  `ai:needs-spec`, `ai:stuck`, `ai:disputed`, `ai:ready-to-merge`, `ai:pipeline`, `ai:queued`,
  `ai:running`, `ai:pipeline-halted` and `ai:architecture-review`. The setup guide lists them,
  each with one line that says what it means and who sets it. (issue #169)
- **AC2** The setup command shows the missing harness labels as one of its GitHub changes, and
  creates them only when the owner says yes to it. (issue #169; spec 003 AC15)
- **AC3** Each created label has a description that says what it means. (issue #169)
- **AC4** The setup command never changes or removes a label that exists, also when its case,
  color or description differs. (issue #169)
- **AC5** When every harness label exists, the setup command says so and changes nothing. (repeat)
- **AC6** When a label cannot be created, the setup command names it with GitHub's reason, still
  creates the others, and ends as it does for any other GitHub change that failed. (failure case)
- **AC7** The health check that looks at GitHub fails when harness labels are missing, names all
  of them in one run, and says which command creates them. (issue #169)
- **AC8** When the health check cannot read the labels, it says so and does not pass the check.
  (failure case; spec 003 AC20)
- **AC9** A step in which the harness's guard did not start is not finished: its run record says
  `error`, and the message says that the guard did not start and what to do. (issue #169)
- **AC10** The release notes tell the owner of an existing project to run the setup command once,
  or the health check fails for its missing labels. (spec 001 AC18)

## Decisions

- Offered and not taken: letting a step create a missing label by itself. The team's token would
  then change repository settings that only the owner changes today.

## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Compare the list with every label named in the code, the workflows and the team's instructions | No label is missing on either side |
| AC2 | Run the setup command on a repository that has only GitHub's own labels; answer yes, and once no | The change lists the 20 missing labels (`bug` exists). Yes creates them, no creates none |
| AC3 | Read the created labels | Each has a description |
| AC4 | A repository with `Ready` and with a red `owner:ai` | Both stay as they were, and neither is listed |
| AC5 | Run the setup command a second time | "labels: all there" and no change |
| AC6 | GitHub refuses `screens` | The message names `screens` and GitHub's reason; the other labels are there; the exit code is not 0 |
| AC7 | Remove `ready` and `screens`, then run `harness-doctor --github` | "labels: missing ready, screens. Run `harness-init` to create them." and the check fails |
| AC8 | GitHub refuses to list the labels | "labels: not checked" with GitHub's reason, and the check does not pass |
| AC9 | A run in which the guard's program cannot be installed | The record says `error`; the message starts "The harness's guard did not start" |
| AC10 | Read the release notes of the version | They name the command |
