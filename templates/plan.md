# Plan NNN: Feature name, technical design

Technical plan for `specs/NNN-name.md`, written by the engineer in `vidhi:plan` before any test.
The spec says what and why; this plan says how, and does not restate it. Keep it short. Engineer
voice.

## Contract

Endpoints, request and response shapes, error codes. For owner-only areas (LLM output schemas),
the shape only.

## Changes

Parts of the system that change, and why. New or changed types, functions and data. New
dependencies with a one-line reason. A new architecture decision stops here for the owner (ADR).

## Tests

One line per AC, at least: `- AC1: what the test does`. Every AC needs one.

## Risks

What could go wrong, and how you would notice.

## Rejected options

Each option you considered and did not take, with the reason.

## Checks

Optional: numbered checks `C1`, `C2`... that refine an AC, each naming the AC it serves.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
