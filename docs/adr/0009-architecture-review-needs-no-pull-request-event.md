# 0009: The architecture review needs no pull request event

- **Status:** accepted (by merging the PR that added it)
- **Date:** 2026-12-21
- **Supersedes:** none. Amends ADR 0008 without editing it: the Actions policy now covers only the
  automatic review's caller.

## Context

ADR 0008 kept `pull_request_target` on two callers, the automatic review and the architecture
review, and asked the owner of a public repository to allow both in an Actions policy. The
architecture caller used that event only for the reminder that a review is due. On 2026-12-21 the
owner dropped the reminder (spec 033): it was easy to ignore and started a job on every merge.

## Options considered

1. Keep the event on the architecture caller for future use. Keeps a policy step and a job on every
   merge for nothing.
2. Remove the event from the architecture caller. Its workflow then starts only by hand
   (`workflow_dispatch`) and on comments (`issue_comment`, for `/raise`).

## Decision

Option 2. The architecture caller lists only `workflow_dispatch` and `issue_comment`, and the
reusable workflow has no job for pull request events. The automatic review keeps
`pull_request_target` and the policy, as ADR 0008 says.

## Consequences

- A public repository's Actions policy targets only `.github/workflows/vidhi-review.yml`. A policy
  that also names `vidhi-architecture.yml` does no harm.
- A project moving to this version takes the new caller file in the usual update.
- Option 3 of ADR 0008 (move the reminder to a push) is no longer needed.
