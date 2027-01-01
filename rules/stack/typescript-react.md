# TypeScript with React

Applies to every TypeScript and React folder of the project. Shared rules are in the core rules.
**B** = blocking, **N** = non-blocking.

## TypeScript

- **B** `strict: true`, plus `noUncheckedIndexedAccess`. No `any`; use `unknown` and narrow.
- **B** No `!` (non-null assertion) without a comment saying why. No `// @ts-ignore`; a
  `// @ts-expect-error` needs a comment saying why.
- **B** API responses are validated at runtime against a schema, and types come from the schema.
  Do not declare a second type for the same response.
- Lint with typescript-eslint (strict), format with Prettier. Commit the lockfile; CI installs
  with a frozen lockfile.

## Architecture

- **B** The layers of the architecture rule: screens and routes, hooks and use cases, the API
  module and other adapters, and pure domain code. `import/no-restricted-paths` (or an equivalent
  lint rule the project names) enforces the direction in CI.
- **B** Domain code imports nothing from React, the API module or the browser.

## Design

- **N** Start with a plain function. A component renders; a hook holds state and effects; pure
  rules live outside React.
- **N** Share behaviour with a hook or a function, not with class inheritance or components that
  wrap components.
- **N** Model the cases of a value as a discriminated union, so a missed case is a type error.
- **N** Add a prop when a second user needs it, not before.

## Components

- Function components only. One component per file, named after the component.
- Folder by feature; shared pieces in a shared components folder.
- **B** Components never call `fetch`. API access goes through one API module, and data fetching
  lives in hooks.
- **B** Server data through a query library; local UI state through `useState` or `useReducer`.
  A global store needs an ADR.

## Styling and accessibility

- **B** Styling through the project's design tokens; colours only in the tokens file. No inline
  styles except values computed at runtime.
- Mobile first; every screen works at the project's breakpoints.
- **B** Semantic HTML first. Every control has an accessible label and is usable by keyboard, with
  a visible focus style. Automated accessibility checks report no violations.
- **B** Model or user text renders as text: no `dangerouslySetInnerHTML`. Tokens never in
  `localStorage`.

## Tests

Vitest and Testing Library for units and components, Playwright for end to end, acceptance
scenarios as Gherkin. Tests never call the real backend: mock the API.
