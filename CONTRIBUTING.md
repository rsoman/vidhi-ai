# Contributing to vidhi-ai

This is how to change the harness itself. To use the harness in your own project, follow the
[setup guide](docs/setup-guide.md) instead.

## What you need

- `git` and [`uv`](https://docs.astral.sh/uv/getting-started/installation/). `uv` brings the right
  Python (3.12 or later).
- If you work with Claude Code, your own Claude subscription. You do not need anyone else's token
  or keys, and you should not ask for them.

## Set up and check

```
git clone https://github.com/rsoman/vidhi-ai
cd vidhi-ai
uv sync --locked
```

Run these before you push. CI runs the same ones:

```
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run lint-imports
uv run pytest --cov=vidhi --cov-fail-under=80
```

## How a change gets in

1. Start from an issue. Say on the issue that you are taking it.
2. A change in behaviour needs a spec first: numbered acceptance criteria in `specs/`, in a pull
   request that holds only the spec and the product pages. A maintainer approves it before any code.
3. Write the tests from those criteria, show them failing, then write the code. Never weaken a test
   to make it pass.
4. Keep the pages current in the same pull request: `docs/product/` says what the harness does,
   `docs/system/` says how it is built. A code pull request that leaves the system pages unchanged
   says why (`Docs: no system change - <reason>`).
5. Open a pull request from a branch or a fork. It needs green checks, an independent review and a
   maintainer's approval ([`CODEOWNERS`](.github/CODEOWNERS)). Nobody approves their own.

New technology needs an [architecture decision record](docs/adr/README.md) first. The full rules
are in [`CLAUDE.md`](CLAUDE.md) and [`rules/`](rules/): they apply to people as well as to Claude.
Code is kept simple, with a short plain docstring on every function and class.

## Releasing a version

Maintainers follow [`docs/releasing.md`](docs/releasing.md).

## Things to know

- No pull request here gets an AI review on its own. Ask for a review in a comment on the pull
  request; a maintainer arranges it.
- A maintainer reviews and merges. An approver (the `HARNESS_OWNER` repository variable) is someone
  who can start the AI team with comments. Being a maintainer does not make you one.
- The AI team and the architecture review on this repository start only for approvers, and run on
  the repository owner's Claude subscription.
- Never commit secrets, keys or `.env`.
- Report a security problem privately: see [`SECURITY.md`](SECURITY.md).
- Contributions are under the repository's [licence](LICENSE).
- Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md).
