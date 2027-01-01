# Vue

Applies to every Vue 3 folder of the project. Loads with `stack/typescript.md`; list both in the
stack. Shared rules are in the core rules. **B** = blocking, **N** = non-blocking.

## Coding guidelines and good practice

- **B** Composition API with `<script setup lang="ts">` only. No Options API and no
  `defineComponent({ data, methods })`.
- **B** Lint runs eslint-plugin-vue `flat/recommended` in CI, with `vue/no-v-html` as an error so
  text from a user or a model is never shown as HTML. *(my choice)*
- **B** Props and events are typed in the call: `defineProps<{ total: number }>()`,
  `defineEmits<{ select: [id: string] }>()`. Two-way binding through `defineModel`. *(my choice)*
- **B** A template shows values; it does not work them out. An expression with more than one
  operator or a call that decides something moves to a `computed`:
  `v-if="canCheckout"`, not `v-if="cart.items.length > 0 && !user.blocked"`. A long `computed`
  is split into small named ones (`basePrice`, `discount`, `finalPrice`). *(my choice)*
- **B** A value worked out from other state is a `computed`. `watch` and `watchEffect` are only for
  side effects (saving a draft, focusing a field); a `watch` that only sets another ref is a
  `computed` instead. *(my choice)*
- **B** Reactivity survives being passed on. A destructured prop goes to `watch` or a composable as
  a getter, `useTotal(() => total)`; values read from a store use `storeToRefs(cart)` (actions can
  be taken directly). *(my choice)*
- **B** Styles are `<style scoped>` or CSS modules, except in the App and layout components, and
  use the project's design tokens; colours only in the tokens file. *(my choice)*
- **B** Semantic HTML first. Every control has an accessible label, works by keyboard and shows
  focus. Automated accessibility checks in the tests report no violations. *(my choice)*
- **N** Route views are loaded lazily (`component: () => import("./OrderView.vue")`). A view reads
  route params and passes them to child components as props, so children do not depend on the
  router. *(my choice)*
- **N** Folder by feature; shared pieces in one shared components folder. *(my choice)*

## State and data

- **B** Server data goes through the query library (for example TanStack Query for Vue), called in
  a composable. *(query library decided; the example name is my choice)*
- **B** Components and stores reach the backend only through one API module, with one function per
  endpoint (`getOrder(id)`, `createOrder(input)`) that parses the response into domain types. No
  generic `request(url, options)` for callers. *(my choice)*
- **B** Pinia holds only state that two or more screens share (the signed-in user, a cart).
  State of one screen stays in that component or its composable, and server data is never copied
  into a store.
- **B** Stores are setup stores, `defineStore("cart", () => { ... })`, that return every state
  property and expose actions, not a setter for every field. *(my choice)*

## SOLID, DRY and design patterns

- **B** A component does one job: it either shows what its props give it and emits events, or it
  wires a screen to composables and stores. A component that fetches, holds a form and draws a
  table is split. Presentational components read no store. *(my choice)*
- **B** A component grows through slots and props, not through a flag per caller. A third boolean
  prop that changes layout (`compact`, `inModal`, `noHeader`) means a slot or a second component.
  *(my choice)*
- **B** Logic used by two components is a composable: named `useX`, called at the top of
  `<script setup>`, taking refs or getters (read with `toValue`), returning a plain object of refs
  and functions, and cleaning up what it starts in `onUnmounted`. Mixins are not used.
  *(my choice)*
- **B** A composable gets the API module or other services through its arguments or `inject` with
  a typed `InjectionKey`, so a test can pass a fake. `provide`/`inject` is not a second global
  store. *(my choice)*
- **N** A component takes the fields it shows, not a whole entity, when the entity carries data it
  never uses: `<PriceTag :amount :currency>`, not `<PriceTag :order>`. *(my choice)*
- **N** A set of variants that grows (payment methods, widget types) is a map from kind to
  component rendered with `<component :is>`, so a new variant is one new file. Use it only when
  the PR names that change. *(my choice)*
- **N** Parent and child talk through props and events; screens share through Pinia. An event bus
  is not used. *(my choice)*

## Architecture

- **B** The layers of the architecture rule: route views, composables (the use cases of the
  screen), the API module and other adapters, and pure domain code. The import lint named in
  `stack/typescript.md` enforces the direction. *(my choice)*

## Tests

- **B** A component test mounts the component with its real children, acts as a user would (click,
  type) and checks what is shown or emitted, finding elements by role and label. A test that only
  compares a snapshot is not enough. *(my choice: the testing library is open)*
- **B** Component and composable tests replace the API module with a fake; they never reach a real
  backend. *(my choice)*
- **N** End-to-end tests with Playwright cover the acceptance scenarios that cross screens.
  *(my choice)*
