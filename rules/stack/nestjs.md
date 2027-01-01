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
| Core | plain TypeScript, no decorators | domain types, rules, domain errors *(my choice)* |

- **B** A controller method validates nothing by hand, calls one service method and maps its
  result to a response DTO. A condition on what the user may do is in the service.
- **B** Database code (queries, the ORM, transactions) appears only in repositories. A repository
  returns domain types, never an ORM entity or a query builder. *(my choice: the second sentence)*
- **B** The import lint named in `stack/typescript.md` enforces the direction, including that core
  imports nothing from `@nestjs/*`. *(my choice)*

## Coding guidelines and good practice

- **B** Every input is validated at the edge by one global pipe: `StandardSchemaValidationPipe`
  with the project's schemas, or `ValidationPipe` with DTO classes. Unknown fields are rejected
  (a strict object schema, or `whitelist` with `forbidNonWhitelisted`). A string field has a
  maximum length, a number a range, a list a maximum size. *(my choice: which pipe is open)*
- **B** A controller returns a response DTO built from the domain type, never an entity or a
  repository result, so a new column never leaks to the client. *(my choice)*
- **B** Services throw domain errors, not `HttpException`, so a queue consumer or a second entry
  point can call them too. One filter registered with `APP_FILTER` maps each domain error to a
  status code (`OrderNotFound` becomes 404) and any other error to a 500 with no detail.
  *(my choice)*
- **B** Auth is a global guard. A public endpoint carries a `@Public()` decorator, so
  `grep @Public` lists every public endpoint. *(my choice)*
- **B** Settings come from `ConfigModule` with a `validationSchema`, so a missing value stops the
  app before it listens. Services read typed config (`registerAs` with `ConfigType`, or
  `getOrThrow`). *(my choice)*
- **B** Interceptors, middleware and guards do cross-cutting work only (auth, logging, timing). A
  business rule in one of them moves to a service. *(my choice)*
- **N** Logging through a logger injected into the class (Nest's `Logger` or the project's), so a
  test can replace it and check what was logged. *(my choice)*
- **N** A request does no long work inline. Work that takes seconds goes to a queue or job the
  project names. *(my choice)*

## SOLID, DRY and design patterns

- **B** Dependencies come through the constructor. A provider does not `new` a service,
  repository or client, and does not fetch one with `ModuleRef.get`. *(my choice)*
- **B** A service depends on a repository interface declared as an abstract class, which is also
  its injection token, and the module binds the real one:
  `{ provide: OrderRepository, useClass: SqlOrderRepository }`. A test binds a fake the same way.
  *(my choice)*
- **B** Modules and providers have no cycles, so `forwardRef` is not used. A cycle means code is in
  the wrong module: move it or extract a third module. *(my choice)*
- **B** A module exports its services and keeps its repositories private. Another module that
  needs the data calls the owning module's service. *(my choice)*
- **B** One feature per module and per service. A service method that serves two features is
  split. *(my choice)*
- **N** A repository interface has the methods its services use, not a generic
  `BaseRepository<T>` with every query. No generic CRUD base classes. *(my choice)*
- **N** A behaviour that will gain variants (a second payment provider, another notification
  channel) is one provider per variant behind one token, chosen in the module, not a `switch` in
  the service. Use it only when the PR names that change. *(my choice)*
- **N** A client that needs settings to build is a factory provider (`useFactory`) in the module,
  not built inside a service. *(my choice)*

## Tests

- **B** Services are tested with `Test.createTestingModule`, the real services of the module, and
  fakes only for repositories and outside clients, bound to the same tokens. *(my choice)*
- **B** Each controller has HTTP tests against the Nest app (supertest) with adapters faked: the
  status codes, the 400 on bad input, and the 401 and 403 of the security rule. *(my choice)*
- **B** Repository tests run against a throwaway database started for the test run, in their own
  suite, never against a shared or real one. *(my choice: open question)*
