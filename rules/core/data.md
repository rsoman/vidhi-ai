# Data and outside services

Applies to code that keeps data in a database or calls an outside service. **B** = blocking,
**N** = non-blocking.

## Changes to data (B)

- A use case that changes data does it in one transaction.
- The database enforces what must always hold (keys, foreign keys, unique, not null, checks), not
  only the code. Schema changes are versioned migrations in the repository.
- Code that reads a value and then updates from it (stock, balance, seat) uses a version check or
  a row lock, and a test runs two such updates at once and shows only one wins.
- The caller is told a change succeeded only after the commit. Emails, messages and other side
  effects go out after the commit. Where losing one matters, it is saved in the same transaction
  (an outbox) and sent from there.

## Reading and calling

- **B** A response is built from domain types, never a database record, so a new column never
  leaks to the client.
- **B** A list that can grow without a known limit pages its results and caps the page size. A small
  list returned whole needs the owner's yes, and the code states the limit.
- **B** Related data loads in one query or one batch, never one query per row in a loop.
- **B** A column used to filter, join or sort gets an index in the same migration.
- **B** Every call to an outside service has a timeout.
- **B** Work that takes seconds does not run while handling a request; it goes to a job.
- **N** A cache sits behind an interface, and the PR says when its data goes stale.
