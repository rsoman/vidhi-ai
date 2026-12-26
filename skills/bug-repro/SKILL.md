---
name: bug-repro
description: Write the failing test that reproduces a triaged bug and open the bug's PR. Usage /vidhi:bug-repro <issue>.
disable-model-invocation: true
---

Spec 002 AC26, spec 041. `harness-step` has already checked that the bug was triaged.

On GitHub, do every read, search, comment, push, pull request and label with
`uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github` (`--help` lists its commands), never with `gh` or
`git push`. Longer text goes on standard input.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   engineer --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/engineer.md` and act as the engineer.
2. Read the bug issue, the triage comment, an approver's answer to it (the lines under `/run-next`), and the spec AC or page criterion it names. The issue
   labelled `ai:needs-spec`? Nothing covers the bug: say so on the issue and stop.
3. Branch `bug-<issue>` from the default branch; if it already exists, continue on it.
   A comment of the harness on the issue says `Its work is on the branch` and names one? Then
   go on from that branch and do not start a second one.
4. Write the smallest test that shows the bug as the issue reports it, at the level the triage
   comment names (public API or UI first). Change no other code. Run it: it must fail by assertion,
   because of the reported behaviour.
5. Commit `Red: bug #<issue>`, push, and open a draft PR labelled `owner:ai` and `bug` whose body
   has the line `Closes #<issue>`, names the spec AC or the page criterion (a PR tied to a page criterion has no spec, and needs
   none), and shows the failing output under "Red
   evidence". An open PR for the branch: update it instead.
6. Cannot reproduce it? Comment what you tried on the issue, label it `ai:needs-human`, and open
   no PR.
