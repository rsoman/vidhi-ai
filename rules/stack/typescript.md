# TypeScript

Applies to every TypeScript folder of a project that lists `typescript` in its stack, with a
framework rule beside it (`vue`, `nestjs`). Shared rules are in the core rules.
**B** = blocking, **N** = non-blocking.

## Coding guidelines and good practice

- **B** `tsconfig` has `strict: true` and `noUncheckedIndexedAccess`; lint runs typescript-eslint
  `strict-type-checked` in CI. A rule turned off for one line or file has a comment saying why.
  *(my choice)*
- **B** Data from outside the program (HTTP body, API response, file, queue message, environment)
  is parsed where it enters by a schema from one Standard Schema library the project names (for
  example Zod, Valibot or ArkType). The type comes from the schema: `type Order = z.infer<typeof
  orderSchema>`, with no second hand-written type for the same shape. *(my choice)*
- **B** Outside data reaches a type through its schema, not an `as` cast: `orderSchema.parse(body)`,
  not `body as Order`. `as const` and `satisfies` are fine. *(my choice)*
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

- **B** A module exports what other modules use and nothing else. Imports name the file they need;
  an `index.ts` that re-exports a whole folder hides which layer an import reaches and can cause
  import cycles. *(my choice)*
- **N** A module is deep: a small interface with real work behind it. A class or function that only
  passes its arguments on to another adds a layer to read and gains nothing. *(my choice)*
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
- **B** Test files end in `.test.ts` (or `.spec.ts`, one of the two per project), and the project's
  `tests` setting has a pattern that covers every test file, so the harness freezes them wherever
  they live. *(my choice)*
- **B** Tests replace only what is outside the program: outside APIs, time, randomness, and the
  database where no test database is used. The project's own modules run for real; a `vi.mock`
  of one of them is a finding. *(my choice)*
- **B** A test checks what a caller sees (the return value, the screen, the HTTP response), not
  which internal methods were called or in what order. *(my choice)*
- **B** Expected values come from the spec or a worked example, written as literals:
  `expect(total(cart)).toBe(15)`, not a value recomputed the way the code computes it.
  *(my choice)*
- **B** A fake used in tests passes the same contract tests as the real adapter, so both behave the
  same on "not found", duplicates and errors. *(my choice)*
- **B** Time comes from an injected clock or `vi.useFakeTimers()`; never the real `Date.now()` in
  an assertion. *(my choice)*
