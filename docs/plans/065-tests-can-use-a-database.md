# Plan 065: Tests can use a database and other services, technical design

Plan for `specs/065-tests-can-use-a-database.md`. It builds on the test runner of plan 063.

## The problem

A test container has no network. A test that needs PostgreSQL cannot reach it, so the step fails
for every project with a database.

## How it works

```mermaid
flowchart TD
  holder[Holder container, no network] --- db[Service container joins the holder's network]
  holder --- test[Test container joins the same network]
  db -->|ready command succeeds| test
  test --> clean[Remove test, services and holder]
```

For each run of a test file: start a holder (the test image, only waiting) with no network, start each service inside its
network, run the service's ready command until it succeeds (2 minutes at most), run the test, then remove everything with `docker rm -f -v`, also after a failure, because database images create stored data that a plain remove leaves behind. The test and the service meet at `localhost`, and there
is no way out.

Trial on a GitHub runner (2026-12-25): PostgreSQL was ready in 2 seconds; the machine and the
internet were not reachable; a second PostgreSQL on the same port stopped with "Address already in
use".

## Approaches

| Way | For | Against |
|---|---|---|
| Shared network of a holder with none | No way out at all; `localhost` and usual ports | Two services cannot share a port |
| A Docker `--internal` network | Services have their own names | A trial showed the test can still reach the runner |
| Run the service inside the test image | One container | Every project builds its own image |
| GitHub's job services | Ready made | Listed in the workflow, so not set in project settings, and they have a network |

## The choice

The holder. Given up: two services on one port, which the message names.

## Design

| Part | One job |
|---|---|
| `core/project.py` | Reads `[[runners.services]]`: `name`, `image`, `env`, `ready` |
| `adapters/docker.py` | Start detached, run a command in a container, state and memory, remove |
| `services/test_services.py` (new) | Start a kind's services, wait, say why one failed, remove them all |
| `services/test_runner.py` | Wraps each container run in the services, when the kind has any |

```toml
[[runners.services]]
name = "db"
image = "postgres:16@sha256:..."
env = { POSTGRES_PASSWORD = "test-only" }
ready = ["pg_isready", "-h", "127.0.0.1"]
```

A service may run as its image's own user, with Docker's usual rights, never privileged, with no
folder of the runner, 4 GB and 512 processes. Image digests, the health check and the age warning
reuse what plan 063 builds for test images.

Plan 066 uses `services/test_services.py` for the team's own runs, so it must not depend on the
test runner.

## What could break it

| Change | Effect | Answer |
|---|---|---|
| Many test files and a slow service | Starting per file takes long | Accepted (AC4); start once and reset would need per-database knowledge |
| A service that needs files to start (seed data) | Cannot be given | Not asked for; a setting can be added |
| Two services on one port | One stops | Named in the message |
| A service that needs the internet | Does not work | On purpose |

## Promises

1. A test reaches its services and nothing else.
2. Every run starts from fresh services, and none is left behind.
3. A service problem never gives a verdict on the tests.
4. A service gets no key.

## Tests

- AC1, AC2: a real PostgreSQL in CI; a slow start; the install command cannot reach it.
- AC3, Promise 1: connect to the service, a website and the machine.
- AC4, Promise 2: one file makes a table, the next looks for it.
- AC5: stop a run part way, list containers and stored data.
- AC6, Promise 4: the service's environment and files.
- AC7, Promise 3: each of the four failures and its message.
- AC8: no digest. AC9: connection values with no service on a computer. AC10, AC11: documents.

## Contract

A service failure is a "not run" result with the service's name and reason (plan 063's contract).

## Changes

The files in Design, `services/doctor.py`, `services/setup_files.py`, setup guide, `CHANGELOG.md`.
No new dependency.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
