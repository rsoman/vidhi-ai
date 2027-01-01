# Testing: strict TDD, acceptance tests from the ACs

Applies to all code. **B** = blocking, **N** = non-blocking.

## Acceptance criteria first, approved before code (B)

1. The spec lists numbered acceptance criteria (`AC1`, `AC2`...) as plain, functional sentences:
   positive, negative and edge cases. Technical design goes in the plan, not in the spec.
2. The spec goes in a spec-only PR. An approver approves the ACs before any code for it starts.
3. The engineer writes Given/When/Then scenarios from the ACs, each tagged with the AC it covers
   (`@AC3`) and with the spec it belongs to (`@spec-007`), then the failing tests. A mechanical check
   fails any AC with no tagged scenario and any tag the spec does not have. The lead engineer reviews them against the ACs before any code.
4. The code implements exactly those ACs. Changing an AC means changing the spec, with the
   owner's approval. Never change acceptance criteria to make a test pass.

## Strict TDD (B)

1. **Red.** Write the test first, from the spec. Run it and see it fail for the right reason (an
   assertion or a missing behaviour, not an import typo).
2. **Green.** Write the least code that makes it pass.
3. **Refactor.** Clean up with the tests still green.

In a run of the harness, it puts the failing output of the new tests on the PR itself. In any other
PR, paste it in under "Red evidence". Exempt: pure docs, formatting, dependency bumps and config
without behaviour; say so in the PR.

## Coverage (B)

- Every acceptance criterion has a test, named or tagged so the reader can match it to the spec.
- At least 80% of changed lines are covered.

## What a test proves (B)

- Tests replace only what is outside the program: outside APIs and systems, time and randomness.
  The project's own modules run for real; a mock of one of them is a finding. A fake adapter
  behind one of the project's interfaces is not a mock of a module.
- A test checks what a caller sees (the return value, the screen, the response), not which
  internal methods were called or in what order.
- Expected values come from the spec or a worked example, written as literals, not worked out
  the way the code works them out.
- A fake passes the same tests as the real adapter, so both behave the same on "not found",
  duplicates and errors.

## General (B)

- Tests are deterministic: no network, no real clock, no randomness without a fixed seed.
- CI never calls paid APIs. Mock external providers behind an interface.
- One behaviour per test, named for the behaviour: `test_unknown_environment_is_rejected`.
- Each acceptance scenario keeps the spec's wording. Step definitions stay thin; logic goes in
  fixtures or helpers.
- UI tests find elements by role and label; test ids only when no role fits (**N**).
- Never skip, disable or quarantine a test to get green. Never weaken a frozen test.
