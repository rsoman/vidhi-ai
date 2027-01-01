# Plan NNN: Feature name, technical design

Technical plan for `specs/NNN-name.md`, written by the engineer in `vidhi:plan` before any test.
The spec says what and why; this plan says how, and does not restate it. It has two parts: a page
the owner approves from, and a build sheet that leaves the builder no design choice to make.

## For the owner

At most 400 words, headings included. A person who has forgotten the ticket reads this and can
say yes or no. Each heading holds something, or "None" with the reason.

### The problem

What is wrong today, in plain words, with one example.

### How it will work

What happens once it is built, in a few steps.

### What you see, risk and pay

What changes for the owner, what can go wrong for them, and what it costs.

### Choices

Each choice made, with its reason. A costly choice (expensive to change later, or one that changes
what you see, risk or pay) was asked as a numbered question, and its answer is stated here.

### Not tried

What the plan relies on and nobody has tried, with what happens if it is wrong.

## Build sheet

## How it works

The flow, step by step, with a diagram (a Mermaid block). A small change needs no diagram.

## Approaches

Each way considered, with four things: what you get, what it adds, what can go wrong, and when the
recommendation would be wrong. When there is only one sensible way, say so and why; do not make up
another.

## The choice

The way taken, why, and what is given up.

## Design

Which part is responsible for what. Say whether each part has one job, whether any logic is
repeated, and how it can be extended without rewriting it.

## What could break it

Each future change that would make the design fail or need an extensive rewrite: what would break,
how likely it is, where it is known from, and whether the design handles it or why the risk is
accepted. Build nothing for a requirement that does not exist.

## Reuse

What already exists that the change reuses. For each new thing that is like an existing one, why
the existing one is not used.

## Walkthrough of one case

One real example and one failure, each followed from start to finish.

## Rules applied

For each technology of the project: which of its rules shaped the design and how, or why none did.
Name each old breach in the code the change touches. A technology with no rules also gets
"No rules for <name>." under "Not tried" on the owner's page.

## Parts

For each part, class and interface the change adds or alters: its one job, what it must not do,
what it passes on, and where differences such as operating systems are handled.

## Promises

Each thing this plan says the build will do, change or answer, numbered from 1.

1. The first promise.

## Changes

Parts of the system that change, and why. New or changed types, functions and data. New
dependencies with a one-line reason. A new architecture decision stops here for the owner (ADR).

## Tests

One line per AC and per promise, at least: `- AC1, Promise 1: what the test does`. Every AC and every
promise needs one. When a promise cannot be tested: `- Promise 2: no test, because ...`.

## Contract

Endpoints, request and response shapes, error codes. For owner-only areas (LLM output schemas),
the shape only.

## Checks

Optional: numbered checks `C1`, `C2`... that refine an AC, each naming the AC it serves.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.

A technology with no rules is named under "Not tried" in every plan, small ones too.

A small change (a spec that needs no plan review) has the page for the owner, and in the build
sheet only "The choice", "Reuse", "Promises", "Changes" and "Tests".
