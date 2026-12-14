# Delivery: branches, PRs and checks

Applies to every change. **B** = blocking, **N** = non-blocking.

## Feature flow

1. Spec-only PR with the acceptance criteria. An approver approves.
2. Code PR: red tests first, then implementation, then refactor.
3. Verify before push, open the PR from the project's template.
4. Independent review and an approver's review. Fixes go as new commits; no history rewrites on
   pushed work.
5. Only the owner merges.

## Branches and PRs

- **B** Short-lived branches off the default branch. Stack a PR on another only when it truly
  depends on it, at most two deep.
- **B** Merge needs: CI green, no blocking finding open, and an approver's approval.
- **N** About 400 changed lines at most, not counting generated files and lockfiles. Bigger needs
  a reason in the PR or a proposed split.

## Verify before push (B)

"Done" means the checks passed, not "I think it works". Run the project's lint, format, type and
test commands before every push. Never bypass a hook with `--no-verify`.
