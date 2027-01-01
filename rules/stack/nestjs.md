# NestJS

Applies to every NestJS folder of the project. Loads with `stack/typescript.md`; list both in the
stack. Shared rules are in the core rules. **B** = blocking, **N** = non-blocking.

## Layers

The layers of the architecture rule, in each feature module:

| Layer | Nest piece | Holds |
|---|---|---|
| Entry points | controllers (and resolvers, gateways, queue consumers) | routes, input DTOs, status codes |
| Use cases | services | what happens and in what order |
| Adapters | repositories, clients for outside APIs | database code only in repositories |
| Core | plain TypeScript, no decorators | domain types, rules, domain errors |

- **B** A controller method validates nothing by hand, calls one service method and maps its
  result to a response DTO.
- **B** Database code (queries, the ORM, transactions) appears only in repositories and the
  transaction adapter. A repository returns domain types, never an ORM entity or a query builder.
- **B** The import lint named in `stack/typescript.md` enforces the direction, including that core
  imports nothing from `@nestjs/*`.

## Data layer (ACID)

- **B** Atomic: a use case that changes data does it in one transaction, opened by the service
  through one interface (`await this.transaction.run(async () => { ... })`). The real work sits in
  an adapter, and repositories join the running transaction instead of opening their own.
- **B** Consistent: the database enforces what must always hold (keys, foreign keys, unique, not
  null, checks), not only the code. Schema changes are versioned migrations in the repository.
- **B** Isolated: transactions use the database's default level. Code that reads a value and then
  updates from it (stock, balance, seat) uses a version check or a row lock, and a test runs two
  such updates at once and shows only one wins.
- **B** Durable: the response is sent only after the commit; emails, messages and other side
  effects go out after the commit, never before.

## Coding guidelines and good practice

- **B** Every input is validated at the edge by one global `StandardSchemaValidationPipe` with the
  project's schemas. Object schemas reject unknown fields, a string has a maximum length, a number
  a range and a list a maximum size.
- **B** A controller returns a response DTO built from the domain type, never an entity or a
  repository result, so a new column never leaks to the client.
- **B** Services throw domain errors, not `HttpException`, so a queue consumer or a second entry
  point can call them too. One filter registered with `APP_FILTER` maps each domain error to a
  status code (`OrderNotFound` becomes 404) and any other error to a 500 with no detail.
- **N** Logging through a logger injected into the class, so a test can replace it.
- **N** A request does no long work inline; work that takes seconds goes to a queue or job.

## Security and settings

The product picks its sign-in method and roles; the code that applies them follows these points.

- **B** Sign-in is checked once, at the edge, by a guard that runs before every handler. Every
  route is protected unless the code marks it public, so one search lists the public routes.
- **B** Whether a user may act on a record is decided in the service from the record's own data,
  never from an id or role the client sends: load the order, then check it belongs to the caller.
- **B** Settings come from `ConfigModule` with a `validationSchema`, so a missing value stops the
  app before it listens.
- **B** Guards, middleware and interceptors do cross-cutting work only (sign-in, logging, timing).
  A business rule in one of them moves to a service.

## SOLID, DRY and design patterns

- **B** Dependencies come through the constructor. A provider does not `new` a service,
  repository or client. `ModuleRef.get` only reads from a module loaded by `LazyModuleLoader`.
- **B** A service depends on a repository interface declared as an abstract class, which is also
  its injection token; the module binds the real one:
  `{ provide: OrderRepository, useClass: SqlOrderRepository }`. A test binds a fake the same way.
- **B** Modules and providers have no cycles, so `forwardRef` is not used. A cycle means code is in
  the wrong module: move it or extract a third module.
- **B** A module exports its services and keeps its repositories private. Another module that
  needs the data calls the owning module's service.
- **B** One feature per module and per service. A service method that serves two features is split.
- **N** A feature module is self-contained (no global state, nothing run on import), so a job or a
  serverless function can load it with `LazyModuleLoader` when start-up time matters.
- **N** A repository interface has the methods its services use; no generic `BaseRepository<T>`.
- **N** A behaviour that will gain variants (a second payment provider) is one provider per variant
  behind one token, chosen in the module, when the PR names that change.

## Tests

- **B** Services are tested with `Test.createTestingModule`, the module's real services, and fakes
  only for repositories and outside clients, bound to the same tokens.
- **B** Each controller has HTTP tests against the Nest app (supertest) with adapters faked: the
  status codes, the 400 on bad input, and the 401 and 403 of the security rule.
- **B** Repository tests run in their own suite against a throwaway database started for the test
  run, never a shared or real one. This is the one allowed exception to "no network in tests".
