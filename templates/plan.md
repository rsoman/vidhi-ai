# Plan NNN: Feature name, technical design

Technical plan for `specs/NNN-name.md`, written by the engineer in `vidhi:tests` before the scenarios.
The spec says what and why; this plan says how. Engineer voice.

## Contract

Endpoints, request and response shapes, error codes. For owner-only areas (LLM output schemas),
the shape only.

## Changes

Modules and files that change, and why. Data model changes. New dependencies with a one-line reason.
A new architecture decision stops here for the owner (ADR).

## Checks

Optional: numbered checks `C1`, `C2`... that refine an AC, each naming the AC it serves.

## Non-behavioural criteria

- [ ] Lint, format, types, build and tests pass in CI.
- [ ] At least 80% of changed lines covered.
