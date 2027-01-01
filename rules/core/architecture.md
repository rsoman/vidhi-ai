# Architecture: layers and where code lives

Applies to all code. How each stack names and enforces its layers is in the stack rules
(`stack/<name>.md`). **B** = blocking, **N** = non-blocking.

## Why

A review reads one change at a time, and each change can look fine while the whole drifts. These
rules give every change a place to go, and the checks below catch a change in the wrong place
without anyone having to notice.

## Layers (B)

Code is split into layers, and a layer calls only the layers below it:

1. **Entry points:** an HTTP route, a CLI command, a UI screen. They read input, call one use case
   and turn its result into a response, a message or an exit code. No business rules.
2. **Use cases (services):** one job each, such as "run a step" or "place an order". They decide
   what happens and in what order. They reach the outside world only through interfaces.
3. **Adapters:** one module per outside system (a database, an API, git, a model provider, the
   file system). Only adapters make network calls, run subprocesses or touch the disk.
4. **Core:** pure rules and data types. No outside calls, no settings reads, no output. Imports
   nothing from the layers above.

Configuration (environment variables, settings files) is read in one place and passed in. One
module builds the real adapters and hands them to the entry points.

## Rules

- **B** A new module goes in the layer of its job. A module that does two layers' jobs is split.
- **B** An entry point works like a controller: it gathers its input, calls a service and shows
  what the service returned. A check on what may happen, a choice of what comes next and the
  wording of a result are the service's work, also in a command line tool.
- **B** Two entry points for the same job (a terminal and a chat, a screen and an API) call the
  same service operations, so both follow the same rules.
- **B** A service never prompts or waits for a person. It returns what it needs, and the entry
  point asks and calls again.
- **N** An operation that only reads is named for what it returns (`status`); one that changes
  something is named for the change (`apply`).
- **B** No import against the layer direction, and no import done inside a function to get around
  a cycle. A cycle means the code is in the wrong layer.
- **B** Loading a file does no work: no network, file or database call, no task started and no
  listener attached. Building a value (a schema, a store, a router) is fine, and the file that starts
  the app is the exception.
- **B** Only entry points print, exit or format a response. Lower layers return results or raise
  errors that name what went wrong.
- **B** Each outside system is called from one adapter module. A second copy of the same call
  (the same subprocess, the same request) is extracted into that adapter.
- **B** The layer direction is checked by a tool in CI (the stack rule names it), not by review
  alone.
- **B** Fail early, and say how to fix it. Check input, settings, access and every other
  precondition at the start, before any slow or costly work and before any change is made, so a
  problem shows up at the earliest point and not halfway through. Every error says what failed,
  where, and what to do about it, and never prints a secret. Several problems found together are
  reported together.
- **N** A function reads at one level: a use case reads like a table of contents, with the detail
  one call down.
- **N** No catch-all `utils` or `helpers` module. Name a module for what it does.

## Design

- **B** A class or function has one job. One that does two is split.
- **B** A class hierarchy, interface or design pattern is used only when the plan names the change
  it makes easier and says what the plain version would look like. The interfaces that the layer
  rules ask for need no such reason.
- **N** Do not repeat logic: the same logic in two places is extracted once it appears a second
  time.
- **N** SOLID: a part can be extended without rewriting it, a subclass works wherever its parent
  does, an interface asks for no more than its user needs, and higher layers depend on interfaces,
  not on concrete classes.
- **B** A design blocks a review only for a breach of a design rule marked **B**, which the
  finding names. A breach of a rule marked **N** under any "Design" heading, here or in a
  stack rule, and a design opinion that no rule covers, are written as design notes in the review
  comment, not as findings. Every other rule marked **N** is reported as the review rule says.
- **B** Only what a change adds or alters has to follow these rules. Name each old breach in the
  code you touch; one that the change leaves as it was is a design note.

## The architecture page (B)

The project keeps one page that says what each layer holds and which module talks to which outside
system. A PR that adds a module, a layer or an outside system updates that page in the same PR. The
reviewer checks each change against that page.
