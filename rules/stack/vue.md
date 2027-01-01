# Vue

Applies to every Vue 3 folder of the project. Loads with `stack/typescript.md`; list both in the
stack. Shared rules are in the core rules. **B** = blocking, **N** = non-blocking.

## Coding guidelines and good practice

- **B** Composition API with `<script setup lang="ts">` only; no Options API.
- **B** Lint runs eslint-plugin-vue `flat/recommended` in CI, with `vue/no-v-html` as an error so
  text from a user or a model is never shown as HTML.
- **B** Props and events are typed in the call: `defineProps<{ total: number }>()`,
  `defineEmits<{ select: [id: string] }>()`. Two-way binding through `defineModel`.
- **B** A template shows values; it does not work them out. An expression with more than one
  operator or a call that decides something moves to a `computed`:
  `v-if="canCheckout"`, not `v-if="cart.items.length > 0 && !user.blocked"`. A long `computed`
  is split into small named ones (`basePrice`, `discount`, `finalPrice`).
- **B** A value worked out from other state is a `computed`. `watch` and `watchEffect` are only for
  side effects (saving a draft, focusing a field).
- **B** Reactivity survives being passed on. A destructured prop goes to `watch` or a composable as
  a getter, `useTotal(() => total)`; values read from a store use `storeToRefs(cart)`.
- **B** Styles are `<style scoped>` or CSS modules, except in the App and layout components, and
  use the project's design tokens; colours only in the tokens file.
- **B** Semantic HTML first. Every control has an accessible label, works by keyboard and shows
  focus. Automated accessibility checks in the tests report no violations.

## Security

- **B** The browser never decides access. Hiding a button or a route is for the user's convenience
  only; the server checks every action again.
- **B** No secret in front-end code or its settings: everything shipped to the browser can be read.

## Loading

- **B** Route views are loaded lazily: `component: () => import("./OrderView.vue")`.
- **B** A heavy part not needed on first load (a chart, an editor, a map) is loaded with
  `defineAsyncComponent(() => import("./SalesChart.vue"))`.
- **B** Code is foldered by feature. One feature never imports another feature's internal files;
  what both need moves to the shared folder, so each feature can become its own chunk.

## State and data

- **B** Server data goes through the query library (for example TanStack Query), in a composable.
- **B** Components and stores reach the backend only through one API module, with one function per
  endpoint (`getOrder(id)`, `createOrder(input)`) that parses the response into domain types.
- **B** Pinia holds only state that two or more screens share (the signed-in user, a cart). One
  screen's state stays in its component or composable; server data is never copied into a store.
- **B** The project writes all its stores in one style, setup or option. State changes through named
  actions, not a setter for every field, and a setup store returns every state property.

## SOLID, DRY and design patterns

- **B** A component does one job: it either shows what its props give it and emits events, or it
  wires a screen to composables and stores. A component that fetches, holds a form and draws a
  table is split. Presentational components read no store.
- **B** A component grows through slots and props, not through a flag per caller. A third boolean
  prop that changes layout (`compact`, `inModal`, `noHeader`) means a slot or a second component.
- **B** Logic used by two components is a composable: named `useX`, called at the top of
  `<script setup>`, taking refs or getters (read with `toValue`), returning a plain object of refs
  and functions, and cleaning up what it starts in `onUnmounted`. Mixins are not used.
- **B** A composable gets services through its arguments or `inject` with a typed `InjectionKey`,
  so a test can pass a fake. `provide`/`inject` is not a second store.
- **N** A component takes the fields it shows, not a whole entity it mostly ignores:
  `<PriceTag :amount :currency>`, not `<PriceTag :order>`.
- **N** A growing set of variants (payment methods) is a map from kind to component rendered with
  `<component :is>`, so a new variant is one new file, when the PR names that change.
- **N** Parent and child talk through props and events; screens share through Pinia. No event bus.
- **B** The layers of the architecture rule: route views, composables (the use cases of the
  screen), the API module and other adapters, and pure domain code. The import lint named in
  `stack/typescript.md` enforces the direction.

## Performance

- **B** A list that can grow past a few hundred rows draws only the rows on screen.
- **B** Props passed to children stay stable: work out `:active="item.id === activeId"` in the
  parent, rather than passing a new object or function on every render.
- **N** Large read-only data sits in a `shallowRef` and is replaced whole, not made deeply reactive.
- **N** Input that calls the server (search as you type) waits until typing pauses.

## Tests

- **B** A component test mounts the component with its real children, acts as a user would (click,
  type) and checks what is shown or emitted, finding elements by role and label. A test that only
  compares a snapshot is not enough. The project picks the testing library.
- **B** Component and composable tests replace the API module with a fake, never a real backend.
- **N** End-to-end tests cover the acceptance scenarios that cross screens.
