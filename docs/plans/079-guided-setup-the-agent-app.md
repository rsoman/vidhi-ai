# Plan 079: The agent App, technical design

Technical plan for `specs/079-guided-setup-the-agent-app.md`. It builds on plan 077 and replaces its
two owner steps for the App.

## The problem

Creating the App by hand takes a form with six permissions, a key download, a file move and three
variables. Example: "Checks: read" is missed, and the architecture review later fails on GitHub.

## How it works

```mermaid
flowchart TD
    C{which App do the project's GitHub variables name?}
    C -- one, key here --> I
    C -- one, no key here --> D[owner makes a new key, or copies the file] --> I
    C -- cannot be read --> X[stop and say why]
    C -- none --> A{key for an App on this computer?}
    A -- yes --> B[ask: use it] --> I
    A -- no --> E[open GitHub with the App filled in] --> F[owner clicks Create]
    F --> G[program receives a one-time code, trades it for id, name and key]
    G --> H[save key, set variables] --> I[open install page] --> J[check installed and permissions]
```

The project's App is read first, so the computer's App is never put in place of another one by
accident. The two repository variables are set as soon as an App is chosen or created, so a stopped
run finds it again. This step comes after the repository exists.

GitHub calls this the manifest flow. The program listens on this computer only (`127.0.0.1`, a port
chosen at random) and opens a page in the browser that sends the filled-in description to GitHub.
After **Create**, GitHub sends the browser back with a code and a check word that the program made.
The program trades the code for the App's id, name and private key. It keeps only those three.

## Approaches

**A. A short-lived listener on this computer receives the code (chosen).**
- You get: one click, and no secret passes through the owner or a chat.
- It adds: a small web listener.
- What can go wrong: the browser is on another computer, such as over remote access, or a firewall
  blocks it. The manual steps are then offered.
- Wrong when: most owners work on remote machines.

**B. The owner copies the code from the address bar into the program.**
- You get: no listener.
- It adds: a paste step.
- What can go wrong: the code, which yields the App's key for one hour, lands in the chat.
- Wrong when: the key must never pass through a chat, which spec 079 AC3 asks.

**C. Manual steps with the values to copy.**
- You get: the least code.
- It adds: nothing.
- What can go wrong: what goes wrong today.
- Wrong when: the App is to be created already filled in, which the issue asks.

## The choice

A, with C as the fallback. The owner tried the flow on Windows on 31 Dec 2026, on a personal
account: GitHub accepted the description with no webhook, returned to `127.0.0.1` with exactly the
permissions asked, and sent no webhook secret. Not tried: an organization account and the install
page.

## Design

- **The permissions** are listed once (core). The description sent to GitHub and the check of a
  reused App both read that list, and a test holds it equal to the guide's.
- **The listener and the trade** (adapter): one job, returns id, name and key. Nothing else leaves it.
- **Key store** (the computer adapter of plan 077): writes the key to `.vidhi` in the home folder in
  a file named after the App's id, readable by the owner only where the system allows, and never
  overwrites a different key.
- **App steps** (service): find, reuse, create, install, check.
- In chat mode the create call waits while the owner clicks, at most 8 minutes, under Claude Code's
  own limit of 10. If the App was created but the key was not saved, the message says that the App
  exists and how to make a new key for it.
- A reused App's permissions are read from its **installation** on the repository, which holds what
  was accepted, not only what was asked.

## Changes since approval (walkthrough with the owner)

- The terminal and the chat call the same operations, `status`, `apply` and `run_command`. In the
  chat the create command waits up to 8 minutes for the click, and the skill gives it a 10 minute
  time limit. A computer that cannot open a browser stops at once and says so.
- The yes is given on a text that names the two repository variables.
- On Windows the key file relies on the home folder's own permissions.
- With no App anywhere, setup first asks "create or have", with create as the default, so that an
  App made by hand can still be given.

## What could break it

| Change | What breaks | How likely, from | Handled |
|---|---|---|---|
| The harness needs a new permission | old Apps lack it | likely, it has happened (Checks and Actions) | yes, the check of a reused App names it |
| GitHub changes the manifest flow | creation | unlikely, documented API | yes, falls back to manual steps |
| One computer needs two Apps | one key setting per computer | unlikely, spec 079 decision | accepted; the owner is warned before a replace |
| Claude Code limits how long a command may run | the wait in chat mode | possible | the program stops first and says what to do |

## Promises

1. No key, client secret or webhook secret is shown, logged or returned to the caller's output.
2. Only the key, id and name are kept.
3. A code whose check word does not match is refused.
4. The listener accepts connections from this computer only and stops after one answer or the limit.
5. No App is created when the computer or the project already has one, without a separate yes.
6. A failed or stopped creation leaves no file and no variable.

## Changes

`core/agent_app.py` (permissions and description), `adapters/app_manifest.py` (new),
`adapters/computer.py` (key store), `adapters/app_token.py` (read the App's permissions and owner),
`services/guided_setup/` (App steps), the guide, `docs/system/` (new outside call), product rows and
the CHANGELOG. No new dependency: the listener and browser opening are in Python's library.

## Tests

With a fake GitHub and a real local listener.

- AC1: the page sent for a personal and an organization repository.
- AC2: the description against the guide's table.
- AC3, Promise 1, Promise 2: the key file, its rights and the variables; output holds no secret.
- AC4: installed and not installed.
- AC5: a computer with a key offers it.
- AC6: a missing permission, and one asked but not accepted, hold the run.
- AC7, Promise 6: refusal, closed page (time limit), stop.
- AC8: a saved key that works and one GitHub refuses.
- AC9, Promise 5: no on replace changes nothing; another account.
- AC10, Promise 5: a second computer creates nothing; a computer with another App's key does not
  replace the project's App; unreadable variables create nothing.
- Promise 3: a wrong check word. Promise 4: only the local address; closed after one answer.

## Non-behavioural criteria

- [ ] Lint, format, types, import rules and tests pass in CI.
- [ ] At least 80% of changed lines covered.
