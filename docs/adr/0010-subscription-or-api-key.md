# 0010: A team run uses a Claude subscription or an API key, never both

- **Status:** proposed
- **Date:** 2026-12-24
- **Supersedes:** none. Amends ADR 0002, "Consequences" (rule 8 and the API key), and the part of
  ADR 0001 section 6 (Q9) that says a move to an API key needs a record in the project.

## Context

Team runs use the owner's subscription token (`CLAUDE_CODE_OAUTH_TOKEN`) or the sign-in Claude
Code saved, and drop `ANTHROPIC_API_KEY`. ADR 0002 says a move to an API key needs a new record,
because an API key is paid per token. Spec 060 asks for both ways. The owner has no API key, so it
ships without a trial against a real one.

Claude Code ranks `ANTHROPIC_API_KEY` above both the subscription token and a saved sign-in, and a
headless run (`-p`) always uses a key that is there; an interactive run asks once and remembers the
answer ([Claude Code authentication](https://code.claude.com/docs/en/authentication), read on
2026-12-24). So passing a key through silently would move a subscriber onto per-token billing.

## Options considered

1. What is present decides, and both at once stops the run. No new setting; a subscriber who keeps a
   key for other tools must remove it.
2. A setting in `.harness/project.toml` picks. Explicit, but the computer and GitHub of one project
   may need different answers, and it is one more thing to fill in.
3. A variable of the harness's own for the key (`VIDHI_API_KEY`). A stray `ANTHROPIC_API_KEY` stays
   ignored, but the name is unfamiliar and the owner chose to stop on both.

## Decision

Option 1. A project or computer has one Claude sign-in: a subscription or an API key. With both, no
team run starts. The harness passes Claude only the one in use.

## Consequences

- Runs on a key cost money per token. The caps on turns and time and the approvers' gates stay the
  only limits of the harness's own; the key's owner sets a spending limit with Anthropic.
- A project with several people can move its GitHub runs to a key without a record of its own.
- The harness depends on the output of `claude auth status` to see a saved sign-in. It stops when it
  cannot read it.
- Revisit after the first run with a real key, and when a spending limit is built (#223).
