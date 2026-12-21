# 0008: Public repositories allow the harness's pull_request_target callers in an Actions policy

- **Status:** proposed (merging the PR that adds it accepts it), amended by ADR 0009
- **Date:** 2026-12-20
- **Supersedes:** none. Amends ADR 0005 (the review's caller trigger) without editing it: the
  trigger stays, and a public repository now also needs the policy below.

## Context

ADR 0005 put the review's caller, `vidhi-review.yml`, on `pull_request_target`, so a PR cannot
change how it is reviewed and a fork's PR can still get a note. The architecture review's reminder
(`vidhi-architecture.yml`, plan 014) uses the same trigger for the same reason.

Since 2 December 2026, GitHub blocks `pull_request_target` runs in every public repository unless
an Actions event policy allows them; private and internal repositories are not affected
([GitHub changelog, 2 November 2026](https://github.blog/changelog/2026-11-02-pull_request_target-blocked-by-default-december-2)).
A blocked run ends as `startup_failure` with no job. On vidhi-ai, which is public, every merge
from 17 December on started `vidhi-architecture.yml` and failed this way. On 20 December the owner
added a repository policy (**Settings > Actions > Policies**) that targets
`.github/workflows/vidhi-architecture.yml` and allows the events `pull_request_target`,
`workflow_dispatch` and `issue_comment`.

A project in a public repository hits the same block for automatic review (REV-11, REV-12) and for
the architecture reminder. Reviews by hand (`workflow_dispatch`) still run.

## Options considered

1. Keep `pull_request_target` and have the owner of a public repository allow the two callers in
   an Actions policy. Keeps every guarantee of ADR 0005; one more setup step, which only an admin
   can do and which `harness-doctor --github` cannot check yet.
2. Move the review to `pull_request`. Needs no policy, but a fork's PR gets no secrets (no note),
   and the PR's own caller file would decide how it is reviewed. Rejected for the reasons in
   ADR 0005.
3. Move the architecture reminder to a push to the default branch, which needs no policy, and keep
   the review on option 1. The reminder reads the merged PR from the push, which needs new code
   and a spec change. Worth doing later; not needed for the first project.

## Decision

Option 1. The callers keep `pull_request_target`. In a public repository the owner adds one Actions
event policy that targets the caller files the project has (`.github/workflows/vidhi-review.yml`,
`.github/workflows/vidhi-architecture.yml`) and allows the events those files list. The setup guide
says how, in step 6. vidhi-ai keeps the policy the owner made for its own caller. Option 3 waits
for its own issue.

## Consequences

- Setting up a public project has one more step in the setup guide. Without it, automatic review
  and the architecture reminder never start, and GitHub shows `startup_failure` on each event.
- `harness-doctor --github` does not check the policy. Adding that check needs a spec and a way to
  read policies through the API, which is not verified.
- Unverified until the next merge on vidhi-ai: that a policy restricted to listed events still
  lets those events start the caller (the reminder runs on `pull_request_target` `closed`).
  Unverified until a project is public: whether a project's single policy can target both callers.
- Allowing the trigger makes the existing safeguards matter more, so they stay as they are: the
  review never checks out a fork's code and replaces the PR's `.harness/` and `.claude/` with the
  default branch's (ADR 0005); the architecture workflow checks out only the default branch, and
  any change to a `ref:` in it is a blocking review finding.
