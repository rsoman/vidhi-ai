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
- **B** Durable: the caller is told a change succeeded only after the commit.
- **B** Emails, queue messages and other side effects go out after the commit. Where losing one
  matters, it is saved in the same transaction (an outbox) and sent from there.

## Coding guidelines and good practice

- **B** Every input is validated at the edge: each `@Body`, `@Query` and `@Param` declares a schema,
  checked by one global `StandardSchemaValidationPipe`, which lets any parameter without one pass.
  Object schemas reject unknown fields, a string has a maximum length, a number a range and a list
  a maximum size.
- **B** A controller returns a response DTO built from the domain type, never an entity, so a new
  column never leaks to the client.
- **B** Services throw domain errors, not `HttpException`, so a queue consumer or a second entry
  point can call them too. One filter registered with `APP_FILTER` maps each domain error to a
  status code (`OrderNotFound` becomes 404) and any other error to a 500 with no detail.
- **N** Logging through a logger injected into the class, so a test can replace it.

## Security and settings

- **B** Sign-in is checked once, at the edge, by a guard that runs before every handler. Every
  route is protected unless the code marks it public, so one search lists the public routes.
- **B** Whether a user may act on a record is decided in the service from the record's own data,
  never from an id or role the client sends: load the order, then check it belongs to the caller.
- **B** Settings come from `ConfigModule` with a `validationSchema`; a missing value stops start-up.
- **B** Guards, middleware and interceptors do cross-cutting work only, never business rules.

## Design

- **B** Dependencies come through the constructor. A provider does not `new` a service,
  repository or client. Use `ModuleRef.get` only for a module loaded lazily by `LazyModuleLoader`.
- **B** A service depends on a repository declared as an abstract class, which is also its token.
  The module binds the real one (`useClass: SqlOrderRepository`); a test binds a fake the same way.
- **B** No cycles between modules or providers, so no `forwardRef`: move code or extract a module.
- **B** A module exports its services and keeps its repositories private to itself.
- **B** One feature per module and per service. A service method that serves two features is split.
- **B** A feature module is self-contained (no global state, nothing run on import, used only
  through its exports), so a job can lazy-load it. An exception needs the owner's yes first.
- **N** A repository has the methods its services use; no generic `BaseRepository<T>`.

## Performance

- **B** A list that can grow without a known limit pages its results and caps the page size. A small
  list returned whole (reports, at most 10) needs the owner's yes; the code states the limit.
- **B** Related data loads in one query or one batch, never one query per row in a loop.
- **B** A column used to filter, join or sort gets an index in the same migration.
- **B** Every call to an outside service has a timeout. Nothing blocking (synchronous file or crypto
  calls, heavy computing) runs while handling a request; work that takes seconds goes to a job.
- **N** A cache sits behind an interface, and the PR says when its data goes stale.

## Tests

- **B** Services are tested with `Test.createTestingModule`, the module's real services, and fakes
  only for repositories and outside clients, bound to the same tokens.
- **B** Each controller has HTTP tests against the Nest app (supertest) with adapters faked: the
  status codes, the 400 on bad input, and the 401 and 403 of the security rule.
- **B** Repository tests run in their own suite against a throwaway database started for the test
  run, never a shared or real one. This is the one allowed exception to "no network in tests".
