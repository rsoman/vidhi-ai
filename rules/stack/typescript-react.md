# TypeScript with React

Applies to every TypeScript and React folder of the project. List `typescript` in the stack too, for
`stack/typescript.md`. Shared rules are in the core rules.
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
  A global store needs an ADR, holds only state that two or more screens share, and never holds
  a copy of server data.
- **B** The API module has one function per endpoint (`getOrder(id)`, `createOrder(input)`).
- **B** A value worked out from props or state is worked out while rendering, not copied into
  state by a `useEffect`. Effects are only for work outside React (saving a draft, focusing a
  field).
- **B** A component grows through `children` and props, not a flag per caller. A third boolean
  prop that changes layout (`compact`, `inModal`, `noHeader`) means composition or a second
  component.
- **B** Logic used by two components is a custom hook, named `useX`, that cleans up what it
  starts.
- **B** Lint runs `eslint-plugin-react-hooks` in CI.
- **B** One feature never imports another feature's internal files; what both need moves to the
  shared folder.

## Loading and performance

- **B** Route screens, and heavy parts not needed on first load (a chart, an editor, a map), are
  loaded with `React.lazy`, or the framework's own lazy loading.
- **B** A list that can grow past a few hundred rows draws only the rows on screen.
- **N** Input that calls the server (search as you type) waits until typing pauses.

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
scenarios as Gherkin. Tests never call the real backend: a fake stands in for it at the network
or behind the API module's interface.

- **B** A component test renders the component with its real children, acts as a user would and
  checks what is shown, finding elements by role and label. A snapshot alone is not enough.
