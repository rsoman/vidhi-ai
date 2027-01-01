# Security

Applies to all code and infrastructure. **B** = blocking, **N** = non-blocking.

## Secrets (B)

- Never commit secrets, keys or `.env`. New settings go in an example file with a safe value.
- CI secrets live in the CI system's secret store. Logs never contain tokens, keys or passwords.

## Dependencies

- **B** Lockfiles are committed; CI installs from them only.
- **B** Every new dependency has a one-line reason in the PR.
- **N** Known-vulnerability audits run in CI where the stack has a tool for it.

## Endpoints and data (B)

- Every endpoint requires auth by default; public endpoints are listed in one place.
- Every protected endpoint has tests for 401 (no or bad token) and 403 (another user's data) once
  it returns user data.
- Every user-supplied field has length and value limits, and unknown fields are rejected.
- Whether a user may act on a record is decided on the server from the record's own data, never
  from an id or role the client sends. Hiding a button or a screen is not access control.
- No secret in code or settings shipped to a browser or a device: all of it can be read.
- Model or user text renders as text, never as raw HTML.
- Store the minimum personal data, and redact it before logging or tracing.
