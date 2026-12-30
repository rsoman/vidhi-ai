# 060: Run on a Claude subscription or an API key

- **Status:** approved (owner); built (issue #244)
- **Owner:** Claude-generated
- **Phase:** v0.3.0 (milestone 2 on GitHub, issue #244)
- **Technical plan:** `docs/plans/060-api-key-or-subscription.md` (written by the engineer after the
  ACs are approved)
- **Plan review:** needed
- **Source:** issue #244, and the owner's answers of 2026-12-24. Lifts the "on an API key" part of
  what specs 003 and 004 leave out of scope.

## Goal

A person who has an API key and no Claude subscription can use the harness, and a person with a
subscription sees no change and is never billed to a key without asking for it.

## Out of scope

- Amazon Bedrock and other providers (#8).
- A spending limit of the harness's own (#223). The key's owner sets limits with Anthropic.
- Choosing a different sign-in per step or per person.

## Journeys

1. **With an API key, on GitHub.** The owner adds the key as a repository secret, adds no
   subscription token, and uses the team as described in the guide. Each run record says the run used
   an API key.
2. **With an API key, on a computer.** The owner sets the key on the computer and runs a step. The
   step says it uses the API key before it starts.
3. **Both at once.** The owner has a subscription and also a key. The step does not start, and says
   which one to remove.
4. **With a subscription.** Nothing changes.

## Assumptions

- Having a key or a token is the choice. There is no setting to fill in.
- On a computer, a subscription sign-in that Claude Code has saved counts as having a subscription.
  So a key left in the environment never takes over from a signed-in subscription without the person
  seeing it.
- No key is available to the project for a trial. The release says so.

## Acceptance criteria

- **AC1** A project on GitHub with an API key secret and no subscription token runs everything that
  calls Claude: each pipeline step (also after `/fix` and a revised plan), the check made before a
  step, the automatic review and a re-review, the architecture review, the interview, onboarding and
  both walkthroughs. (issue #244)
- **AC2** A person with an API key and no subscription runs any step on their computer, also the
  steps they talk to in the terminal. The step says before it starts that it uses the API key and is
  billed to it. If Claude Code would use another sign-in instead, the step does not start. (owner,
  2026-12-24: both)
- **AC3** When both are there (on GitHub both secrets; on a computer a key together with a
  subscription token or a saved subscription sign-in), no team run starts and nothing is changed. The
  message names both and says to remove one. When the computer cannot tell whether a subscription
  sign-in is saved, a run with a key does not start either, and says why. (owner, 2026-12-24)
- **AC4** When neither is there, the run stops before any work. The message names both choices,
  where to set each, and that the project's workflow files must pass the key on. It appears where
  the other missing settings are reported today, together with them. On a computer, a saved
  subscription sign-in counts as there. (spec 004; product owner rule on inputs)
- **AC5** A project that uses a subscription and has no API key set works as before, on GitHub and
  on a computer, without editing any of its files. (issue #244)
- **AC6** The key is given only to Claude. It never appears in a comment, a run log, a saved
  transcript or a run record, and the test runs the harness starts itself do not receive it.
  (spec 001 AC28; #218)
- **AC7** When the key is refused, has no credit left or has reached its spending limit, the run
  says the API key was refused and what to check, wherever a refused token is reported today. The
  pipeline starts no further step until the owner restarts it. (spec 004 AC15; spec 011 AC10)
- **AC8** Each run record, also of a run that fails, says whether the run used a subscription or an
  API key, without any part of the value. (owner can see what was billed)
- **AC9** The health check of the GitHub settings passes with exactly one of the two secrets, and
  fails with none or both, naming them. The check of a computer's settings applies AC3 the same way.
  (spec 003 AC18; AC3)
- **AC10** The setup command and the setup guide offer both choices, say that a key is billed for
  what it uses and where Anthropic sets its limits, and never ask for or print the value. (spec 003
  AC3, AC15)
- **AC11** The release notes say that the API key has not been tried with a real key, what a project
  must change in its workflow files to use one, and that an `ANTHROPIC_API_KEY` kept on a computer
  for other tools now stops a subscriber's team runs. Not testable by a scenario: a reader checks the
  release notes. (owner, 2026-12-24)

## Decisions

- One sign-in per project on GitHub and per computer; never both (owner, 2026-12-24).
- No spending limit in this spec (owner, 2026-12-24).
- SAFE-13 changes: a team run gets the Claude token or the API key, whichever the project uses.
- ADR 0002 says that moving to an API key needs a new record. It is written with the plan and
  approved by the owner before the build.
- Commands a team member runs inside a step can reach the key, as they can the token today
  (#218). This spec does not change that.

## Proof

Criteria are shown with a stand-in for Claude and GitHub; no real key is used.

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Set only the key secret and start each kind of run | Claude is called with the key; the run goes on as with a token |
| AC2 | Set only the key and run a step, then a terminal step; then have the stand-in report another sign-in | `This run uses your API key and is billed to it.` before Claude starts; then no start |
| AC3 | Set both, on GitHub and on a computer (a token, then a saved sign-in); then make the sign-in check fail | `Found both a subscription and an API key. Remove one, then run again.` or `Cannot tell whether a subscription is signed in, so the API key is not used.` No commit, no Claude call |
| AC4 | Set neither, and leave out one more setting | One message naming `CLAUDE_CODE_OAUTH_TOKEN` or `ANTHROPIC_API_KEY`, the workflow files and the other missing setting |
| AC5 | Run the scenarios of today with a token and today's project files | They pass unchanged |
| AC6 | Run steps with a key that the stand-in repeats in its answer; run the new tests of a step | The value is nowhere in comments, logs, transcripts or records; the test run does not see it |
| AC7 | Let the stand-in answer as for a refused key, no credit and a reached limit | `Claude refused the API key: check the key, its credit and its limits.` The pipeline starts no further step |
| AC8 | Finish one run with each, and fail one | The record says `API key` or `subscription` |
| AC9 | Run the health check with none, one and both | Fails, passes, fails; the failures name both secrets |
| AC10 | Run the setup command; read the guide | Both are offered, with the billing sentence and the link to limits |
| AC11 | Read the release notes | The three sentences are there |
