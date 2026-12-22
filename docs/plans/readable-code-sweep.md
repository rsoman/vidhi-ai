# Plan: sweep the code to the readable-code rule, technical design

Technical plan for [issue #116](https://github.com/rsoman/vidhi-ai/issues/116). There is no spec:
nothing a user or a project sees changes. The rule is `rules/core/readable-code.md`. Engineer voice.

## Contract

No behaviour changes. Only docstrings and comments change. No test is edited.

## Changes

One part per layer, stacked, each green on its own:

1. `core/` (and this plan)
2. `adapters/` and `config/`
3. `services/`
4. `cli/` and `release.py`

In each part:

- A docstring says in one or two plain sentences what the function, class or module does. The "Why"
  and "How" paragraphs written under the old rule go.
- Command modules in `cli/` keep their usage lines, which are how an owner learns the command.
- A reason that the code cannot show stays as a one-line comment on the line it is about.
- Jargon in comments is replaced by plain words.

Not changed: code, names, tests, skills, agents and other docs. The functions already follow the
plain flow closely enough to pass the lint limits on size and complexity. Restructuring them would
risk behaviour (the guard above all) for little gain, so it is left out. A function that is still
hard to follow once the long text is gone gets its own issue.

## Checks

- C1: for every changed file, the syntax tree with docstrings blanked is the same before and after.
  This shows that no code changed.
- C2: lint, format, types, import layers and all tests pass.

## Open question for the owner

Should CI flag long docstrings? Proposed answer: yes, as a small test beside
`tests/test_file_size.py` that fails when a docstring is longer than 3 lines, with no list of
exceptions. It is cheap and stops the old style from coming back. It cannot judge plain words,
which stays with review. It is not built until the owner says so.

## Non-behavioural criteria

- [ ] Lint, format, types and tests pass in CI.
