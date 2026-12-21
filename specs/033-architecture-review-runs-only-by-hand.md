# 033: The architecture review runs only when an approver starts it

- **Status:** approved (built, plan 033)
- **Owner:** Claude-generated
- **Phase:** v0.2.0 (milestone 1 on GitHub; the owner chose on 2026-12-21 to make this change
  before the release)
- **Technical plan:** `docs/plans/033-architecture-review-runs-only-by-hand.md` (written by the
  engineer after the ACs are approved)
- **Plan review:** not needed
- **Source:** the owner, in the release thread on 2026-12-21: the reminder "will just become a
  reminder as user can easily choose to ignore it" and adds a run without anything concrete.
  Removes spec 014 AC4. Keeps spec 014 AC15 (`/raise`).

## Goal

The architecture review is a simple run the owner starts whenever they want. The harness no
longer counts merged pull requests or watches release labels to remind anyone, so nothing runs on
every merge, and a public repository needs no extra GitHub setting for the architecture review.
Turning a finding into an issue with `/raise` stays, because it turns advice into tracked work.

## Who it is for

- **The owner**, who decides when a review is worth its cost, and who sets up fewer things.

## Out of scope

- The automatic code review of each pull request, which still needs the GitHub setting in a
  public repository (spec 004).
- The review itself, its report and `/raise`, which stay as specs 014, 030, 031 and 032 say.

## Journeys

1. **Merges.** The team merges 25 pull requests. No reminder comment appears and no architecture
   run starts.
2. **Release.** An approver labels a pull request `release`. No reminder appears.
3. **Review by hand.** The owner starts a review from the Actions tab, reads the report, and
   raises two findings with `/raise A1 A3`.
4. **Upgrade.** A project on the earlier version moves to this one. Its setup files no longer
   start the architecture workflow on merges and labels, and its old reminder setting does no harm.

## Assumptions

- A project upgrades its setup files with the usual version update (spec 013).

## Acceptance criteria

- **AC1** The harness never posts a reminder that an architecture review is due, neither after
  merged pull requests nor when a release is being prepared. (removes spec 014 AC4)
- **AC2** The architecture review workflow starts only when an approver starts a review, or when
  someone comments on a report issue (for `/raise`). A merged or labelled pull request does not
  start it. (owner, 2026-12-21)
- **AC3** In a public repository, the architecture review needs no GitHub Actions policy. The
  setup guide says the policy is needed only for the automatic code review. (spec 004, ADR 0008)
- **AC4** `/raise` works as before. (spec 014 AC15)
- **AC5** A project that still has the old reminder setting runs as before; the setting is ignored,
  and the health check names it as no longer used. (failure message rule)
- **AC6** A project changes only its setup files, in the usual version update; the release notes
  say which file changes and why. (spec 001 AC18, spec 013)

## Decisions

- Owner, 2026-12-21: drop the reminder, keep `/raise`, in v0.2.0 after spec 032 (rather than
  dropping both, or deciding after the release).
