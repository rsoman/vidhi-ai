# Decision records: ADRs and design records

Two kinds of record, both short, numbered and never deleted.

| Kind | Folder | Use for |
|---|---|---|
| ADR (architecture decision record) | `docs/adr/` | technical choices that are costly to reverse |
| Design record | the project's design folder | product and UX rules the UI must follow |

## When to write one

- A choice between real alternatives that someone will ask "why" about later.
- A spec or review settled a rule that code must follow.
- Reversing an earlier decision: a new record that supersedes the old one.

## Process

1. Copy the project's template (or the harness's `templates/adr.md`) to the next free number.
2. Status starts as `proposed`. The owner accepts it by approving the PR.
3. An accepted record is not edited, except its status line, to name the record that supersedes or
   amends it. A change is a new record with `Supersedes: NNNN`, or one that names the sections it
   amends.
4. Before changing architecture or a UI rule, check the accepted records. If a change contradicts
   one, stop and propose a new record instead.
