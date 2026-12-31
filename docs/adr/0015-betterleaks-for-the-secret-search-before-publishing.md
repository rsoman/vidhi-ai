# 0015: Betterleaks for the secret search before publishing

- **Status:** accepted (by merging the PR that adds it)
- **Date:** 2026-12-31
- **Supersedes:** none (amends 0003, section 3, for the guided setup only)

## Context

The guided setup publishes a project's whole history, sometimes to a public repository, and that
cannot be undone. Its search knew five kinds of key from our own patterns. ADR 0003 ruled out a new
scanning tool for the check on pull requests because it would be new tech. A missed secret costs
more here than there, and the owner chose a real scanner (2026-12-31).

## Options considered

1. Keep our own patterns. No new dependency, but only five kinds are found.
2. [gitleaks](https://github.com/gitleaks/gitleaks): well known, but feature complete and getting
   security patches only, and the owner would have to install it.
3. [Betterleaks](https://github.com/betterleaks/betterleaks) (MIT), by the same author, from
   [PyPI](https://pypi.org/project/betterleaks-cli/): installed with vidhi, many more kinds. Young:
   version 2 is weeks old. Chosen.

## Decision

`betterleaks-cli`, pinned to 2.0.3, is a dependency of vidhi. `adapters/secret_scanner.py` is the
only module that runs it, and only the guided setup's secret search uses it. The check on pull
requests and the masking of posts stay as they are.

- Git produces the text and Betterleaks only reads it (`stdin`), so what is searched is what would
  be pushed, and worktrees and submodules need nothing extra.
- Values are redacted, and checking a found key with its provider is switched off on every run.
- Nothing in the project or on the computer changes the search: no config file, ignore list, allow
  comment or `BETTERLEAKS_` variable. Its default list of skipped files (lock files, vendored code)
  is switched off, by writing its own rules to a temporary file with that list emptied.
- The list of file names that usually hold secrets stays ours.

## Consequences

- Passwords, cloud keys and many more are found. It is still not complete (a password inside a
  database address was missed in a trial), and the guided setup keeps saying so.
- About 11 MB more for every install. The wheels cover Windows, macOS and Linux with glibc; a Linux
  without glibc, such as Alpine, is not covered.
- More findings to confirm, some of them false.
- A new version is taken by changing the pin, after the search tests pass with it.
