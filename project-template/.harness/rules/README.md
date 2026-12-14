# Project rules

Rules here change the harness's generic rules for this project only (ADR 0001 section 4):

- `core/<name>.md` (or `roles/`, `stack/`) replaces the generic rule of the same name.
- `core/<name>.extra.md` is added after the generic rule.
- Both for the same rule is an error that names the rule.
- `stack/<name>.md` adds a language or framework the harness does not ship.

Run `harness-rules show <role>` to see exactly what a role follows here.
