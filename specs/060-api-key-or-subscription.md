# 060: Run on a Claude subscription or an API key

- **Status:** draft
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

- **AC1** A project on GitHub with an API key secret and no subscription token runs every team run
  that uses Claude: each pipeline step, the automatic review, the architecture review, the interview,
  onboarding and the walkthrough. (issue #244)
- **AC2** A person with an API key and no subscription runs any step on their computer, and the step
  says before it starts that it uses the API key and is billed to it. (owner, 2026-12-24: both)
- **AC3** When both are there (on GitHub both secrets; on a computer a key together with a
  subscription token or a saved subscription sign-in), no team run starts and nothing is changed. The
  message names both and says to remove one. (owner, 2026-12-24)
- **AC4** When neither is there, the run stops before any work, and the message names both choices
  and where to set each. It is reported together with the other missing settings. On a computer, a
  saved subscription sign-in counts as there, as today. (spec 004; product owner rule on inputs)
- **AC5** A project that uses a subscription works as before, on GitHub and on a computer, without
  editing any of its files. (issue #244)
- **AC6** A project whose workflow files are older than this version and that has only an API key is
  told to take the new workflow files, and no run starts. The release notes say the same. (edge case
  of AC1)
- **AC7** The key is given only to Claude. It never appears in a comment, a run log, a saved
  transcript or a run record, and the tests the team writes do not receive it. (spec 001 AC28; #218)
- **AC8** When the key is refused or has no credit left, the run says the API key was refused and
  what to check, and the pipeline stops further steps until the owner restarts it, as it does for a
  refused token today. (spec 011 AC10)
- **AC9** Each run record says whether the run used a subscription or an API key, without any part of
  the value. (owner can see what was billed)
- **AC10** The health check of the GitHub settings passes with exactly one of the two secrets, and
  fails with none or both, naming them. The check of a computer's settings applies AC3 the same way.
  (spec 003 AC18; AC3)
- **AC11** The setup command and the setup guide offer both choices, say that a key is billed for
  what it uses and where Anthropic sets its limits, and never ask for or print the value. (spec 003
  AC3, AC15)
- **AC12** The release notes say that the API key has not been tried with a real key. Not testable by
  a scenario: a reader checks the release notes. (owner, 2026-12-24: no key)

## Decisions

- One sign-in per project on GitHub and per computer; never both (owner, 2026-12-24).
- No spending limit in this spec (owner, 2026-12-24).
- SAFE-13 changes: a team run gets the Claude token or the API key, whichever the project uses.

## Proof

Criteria are shown with a stand-in for Claude and GitHub; no real key is used.

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Set only the key secret and start each kind of run | Claude is called with the key; the run goes on as with a token |
| AC2 | Set only the key on the computer and run a step | `This run uses your API key and is billed to it.` before Claude starts |
| AC3 | Set both, on GitHub and then on a computer (a token, then a saved sign-in) | `Found both a subscription and an API key. Remove one, then run again.` No comment from the team, no commit, no Claude call |
| AC4 | Set neither, and leave out one more setting | One message naming `CLAUDE_CODE_OAUTH_TOKEN` or `ANTHROPIC_API_KEY` and the other missing setting |
| AC5 | Run the scenarios of today with a token and today's project files | They pass unchanged |
| AC6 | Keep the older workflow files and set only the key secret | `Your workflow files do not pass the API key on. Take the new files of this version (see the setup guide).` |
| AC7 | Run steps with a key that the stand-in repeats in its answer; run the new tests of a step | The value is nowhere in comments, logs, transcripts or records; the tests do not see it |
| AC8 | Let the stand-in answer as for a refused key, then as for no credit | `Claude refused the API key: check the key and its credit.` The pipeline starts no further step |
| AC9 | Finish one run with each | The record says `API key` or `subscription` |
| AC10 | Run the health check with none, one and both | Fails, passes, fails; the failures name both secrets |
| AC11 | Run the setup command; read the guide | Both are offered, with the billing sentence and the link to limits |
| AC12 | Read the release notes | The sentence that the API key is not tried with a real key |
