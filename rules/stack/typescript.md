# TypeScript

Applies to every TypeScript folder of a project that lists `typescript` in its stack, with a
framework rule beside it (`vue`, `nestjs`). Shared rules are in the core rules.
**B** = blocking, **N** = non-blocking.

## Coding guidelines and good practice

- **B** `tsconfig` has `strict: true` and `noUncheckedIndexedAccess`; lint runs typescript-eslint
  `strict-type-checked` in CI. A rule turned off for one line or file has a comment saying why.
  *(my choice)*
- **B** No `as` cast to get past a type error. The reviewer looks for `as Foo` on data from
  outside; validate it instead. `as const` is fine. *(my choice)*
- **B** Data from outside the program (HTTP body, API response, file, queue message, environment)
  is checked at runtime against a schema where it enters, and its type comes from that schema.
  No second hand-written type for the same shape. *(my choice: the schema tool is open)*
- **B** Union of string literals, not `enum`: `type Status = "draft" | "sent"`. *(my choice)*
- **B** A type with a few fixed kinds is a discriminated union, and code that branches on it ends
  with an exhaustive check, so a new kind fails to compile where it is not handled:
  `default: return assertNever(order)`. *(my choice)*
- **B** An error a caller can act on is its own class that extends `Error` (`OrderNotFound`). The
  caller tells errors apart with `instanceof`, never by matching the message text. *(my choice)*
- **B** Settings are read and checked in one config module at start-up. No `process.env` or
  `import.meta.env` anywhere else. *(my choice)*
- **N** Data passed between layers is `readonly`; functions return new values instead of changing
  their arguments. *(my choice)*
- **N** Named exports, so a rename is found by the compiler. A default export only where a tool
  needs one (a Vue single-file component, a config file). *(my choice)*

## SOLID, DRY and design patterns

- **B** A module exports what other modules use and nothing else. No `index.ts` that re-exports a
  whole folder, because it hides which layer an import really reaches. *(my choice)*
- **N** An interface names one job. A caller that uses two methods of a twenty-method interface
  gets a smaller one. *(my choice)*
- **N** A pattern (strategy, factory, adapter) appears only when the PR names the change it makes
  easier, such as "a second payment provider is one new class". Otherwise a plain function.
- **N** Shared types and helpers live in a module named for what they do (`money.ts`), never
  `utils.ts` or `common.ts`.

## Architecture

- **B** The layer direction is checked in CI by `import/no-restricted-paths`, or an equivalent lint
  rule the project names. *(my choice)*
- **B** Domain code (the core layer) imports no framework, no HTTP client and no browser or Node
  API. *(my choice)*

## Tests

Vitest for every test. Acceptance scenarios are `.feature` files run by Vitest.

- **B** The acceptance scenarios live in `.feature` files; their step code stays thin and calls the
  same helpers as the unit tests. *(my choice: the Gherkin runner is open)*
- **B** Test files are named `*.test.ts` and live in the project's test folders (the folders the
  harness freezes), not next to the code. *(my choice)*
- **B** A test replaces outside systems at the interface the code depends on: a fake class or a
  fake provider, not `vi.mock` of the module under test or of a module in the same layer.
  *(my choice)*
- **B** A fake used in tests passes the same contract tests as the real adapter, so both behave the
  same on "not found", duplicates and errors. *(my choice)*
- **B** Time comes from an injected clock or `vi.useFakeTimers()`; never the real `Date.now()` in
  an assertion. *(my choice)*
