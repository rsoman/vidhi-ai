# Plan NNN: Feature name, technical design

Technical plan for `specs/NNN-name.md`, written by the engineer in `vidhi:plan` before any test.
The spec says what and why; this plan says how, and does not restate it. It is written for a person
who decides on the design, so it explains the logic before it names any file. Keep it short.

## The problem

What is wrong today, in plain words, with one example.

## How it works

The flow, step by step, with a diagram (a Mermaid block). A small change may leave the diagram out.

## Approaches

Each way considered, with what speaks for it and against it, and four things: what you get, what it
adds, what can go wrong, and when the recommendation would be wrong. When there is only one sensible
way, say so and why; do not make up another.

## The choice

The way taken, why, and what is given up.

## Design

Which part is responsible for what. Say whether each part has one job, whether any logic is
repeated, and how it can be extended without rewriting it.

## What could break it

Each future change that would make the design fail or need an extensive rewrite: what would break,
how likely it is, where it is known from, and whether the design handles it or why the risk is
accepted. Build nothing for a requirement that does not exist.

## Promises

Each thing this plan says the build will do, change or answer, numbered from 1.

1. The first promise.

## Contract

Endpoints, request and response shapes, error codes. For owner-only areas (LLM output schemas),
the shape only.

## Changes

Parts of the system that change, and why. New or changed types, functions and data. New
dependencies with a one-line reason. A new architecture decision stops here for the owner (ADR).

## Tests

One line per AC and per promise, at least: `- AC1, Promise 1: what the test does`. Every AC and every
promise needs one. When a promise cannot be tested: `- Promise 2: no test, because ...`.

## Checks

Optional: numbered checks `C1`, `C2`... that refine an AC, each naming the AC it serves.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.

A small change (a spec that needs no plan review) may open with only "The problem", "How it works"
and "The choice".
