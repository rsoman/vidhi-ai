# TypeScript

Applies to every TypeScript folder of a project that lists `typescript` in its stack, alone or
with a framework rule such as `vue` or `nestjs`. Shared rules are in the core rules.
**B** = blocking, **N** = non-blocking.

## Coding guidelines and good practice

- **B** `tsconfig` has `strict: true` and `noUncheckedIndexedAccess`; lint runs typescript-eslint
  `strict-type-checked` in CI. A rule turned off for one line or file has a comment saying why.
- **B** Data from outside the program (HTTP body, API response, file, queue message, environment)
  is parsed where it enters by a schema from one Standard Schema library the project names (for
  example Zod, Valibot or ArkType). The type comes from the schema, `type Order = z.infer<typeof
  orderSchema>`, with no second hand-written type for the same shape.
- **B** Outside data reaches a type through its schema, not an `as` cast: `orderSchema.parse(body)`,
  not `body as Order`. `as const` and `satisfies` are fine.
- **B** Union of string literals, not `enum`: `type Status = "draft" | "sent"`.
- **B** A type with a few fixed kinds is a discriminated union, and code that branches on it ends
  with an exhaustive check, so a new kind fails to compile where it is not handled:
  `default: return assertNever(order)`.
- **B** An expected failure is thrown as its own class that extends `Error` (`OrderNotFound`). The
  caller tells errors apart with `instanceof`, never by matching the message text.
- **B** Settings are read and checked in one config module at start-up. No `process.env` or
  `import.meta.env` anywhere else.
- **N** Data passed between layers is `readonly`; functions return new values instead of changing
  their arguments.

## Modules, tree shaking and lazy loading

- **B** Named exports, so a rename is done by the compiler. A default export only where a tool
  needs one (a Vue single-file component, a config file).
- **B** Imports name the file they need. No `index.ts` that re-exports a whole folder: it hides
  which layer an import reaches, causes import cycles and defeats tree shaking. A shared package in
  a monorepo may have one public entry file, listed in its `package.json`.
- **B** Importing a file does no work: no network, file or database call, no task started and no
  listener attached. Building a value (a schema, a store, a router) is fine, so a bundler can drop
  what is unused and a module can be loaded later. The one file that starts the app (`main.ts`,
  with `createApp(App).mount()` or `bootstrap()`) is the exception.
- **N** Dependencies are ES modules (`lodash-es`, not `lodash`). A new front-end dependency states
  its size in the bundle in the PR.

## Design

- **N** A module is deep: a small interface with real work behind it. A class or function that only
  passes its arguments on to another adds a layer to read and gains nothing.
- **N** Shared types and helpers live in a module named for what they do (`money.ts`), never
  `utils.ts` or `common.ts`.

## Performance

- **B** Speed work comes with a measurement: a PR that makes code harder to read to make it faster
  shows the numbers before and after. Until a measurement shows a problem, the code stays simple.
- **N** Independent async calls run together (`await Promise.all([...])`), not one after another.

## Change and refactoring

- **B** A refactoring PR changes structure only: the tests pass without being changed.
- **N** Refactor in small steps, each with the tests passing. To change an interface other modules
  use, add the new one, move the callers, then remove the old one.
- **N** A feature lives in one folder, so moving or removing a feature is moving or removing that
  folder.

## Architecture

- **B** The layer direction is checked in CI by `import/no-restricted-paths`, or an equivalent lint
  rule the project names.
- **B** Domain code (the core layer) is plain TypeScript: it imports no framework, no HTTP client
  and no browser or Node API.

## Tests

Vitest for every unit and component test; a framework rule may name another tool for end-to-end
tests. Acceptance scenarios are `.feature` files run by Vitest through one Gherkin
plugin that the project names in its ADR.

- **B** Step code of the scenarios stays thin and calls the same helpers as the unit tests.
- **B** Test files end in `.test.ts` (or `.spec.ts`, one of the two per project) and may sit next
  to the code. The project's `tests` setting has a pattern that covers every test file, so the
  harness freezes them wherever they live.
- **B** Tests replace only what is outside the program: outside APIs, time, randomness, and the
  database where the rule for the framework allows a fake. The project's own modules run for
  real; a `vi.mock` of one of them is a finding.
- **B** A test checks what a caller sees (the return value, the screen, the HTTP response), not
  which internal methods were called or in what order. Tests at public interfaces let the inside
  change without test changes.
- **B** Expected values come from the spec or a worked example, written as literals:
  `expect(total(cart)).toBe(15)`, not a value recomputed the way the code computes it.
- **B** A fake used in tests passes the same contract tests as the real adapter, so both behave the
  same on "not found", duplicates and errors.
- **B** Time comes from an injected clock or `vi.useFakeTimers()`, never the real clock.
