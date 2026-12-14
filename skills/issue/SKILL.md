---
name: issue
description: Turn the owner's rough line into a GitHub issue through a short Q&A, checking for duplicates first. Usage /vidhi:issue <rough line>.
disable-model-invocation: true
---

Spec 002 AC1.

1. Check the role and load your rules: run `uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-rules show
   product-owner --step`. If it fails, stop and report its message: this step runs only inside
   `harness-step`, which sets the role and the guard. Then read
   `${CLAUDE_PLUGIN_ROOT}/agents/product-owner.md` and act as the product-owner.
2. Decide feature or bug from the line. The matching issue form in `.github/ISSUE_TEMPLATE/` lists
   the fields; the required ones must all be answered.
3. Search open issues (`gh api -X GET search/issues -f q='repo:<repository> is:open <terms>'`, the
   repository from `.harness/project.toml`) and `specs/` for duplicates or overlaps. Name any before
   asking anything else.
4. Ask a few questions at a time, each with a suggested answer, following the form's fields. Skip
   what the owner's line already answers.
5. Show the full draft: title, body in the form's layout, labels (`feature` or `bug`, an area label,
   milestone if known).
6. Create it only after the owner says yes (`gh api repos/<repository>/issues -f title=... -f
   body=...`). On no or changes, revise and show it again. Report the issue link.
