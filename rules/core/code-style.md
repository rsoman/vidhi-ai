# Code style: rules for every language

Language rules are in the stack rules (`stack/<name>.md`). **B** = blocking, **N** = non-blocking.

## Base standards

Adopt the language's established standard and its linter and formatter; write down only what the
project adds. If the linter or formatter accepts it, do not argue about it in review.

## Rules

- **B** No clever one-liners: one condition per comprehension, no nested comprehensions, no
  nested ternaries. Readable beats short.
- **B** Names are full words. Common abbreviations (`id`, `url`, `api`, `db`, `ui`) are fine.
- **N** Size: functions up to about 40 lines, files up to about 300, UI components up to about
  150. Longer code needs a reason in the PR or a linked follow-up issue. Where the stack rule
  names a check for size or complexity, CI enforces it.

## The new-technology gate (B)

Adding a language, framework, database tool, infrastructure tool or test runner needs, in the same
PR or before it, an ADR saying why and a style rule for it (a project rule in `.harness/rules/`).
The reviewer flags any new tool without both. A new library inside the existing stack needs only a
one-line reason in the PR.
