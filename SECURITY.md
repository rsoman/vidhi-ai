# Security

Please do not open a public issue for a security problem.

Report it privately: on the repository's **Security** tab, choose **Report a vulnerability**. Say
what happens, how to repeat it and which version or commit you used.

Fixes go to `main` and into the next release. Older releases are not patched.

Known problem in v0.2.0, fixed on `main`: a `.mcp.json` file in a branch can start a program that
sees a team run's secrets.

Known open problem: tests written by the AI team run with the Claude and GitHub tokens in reach
([#218](https://github.com/rsoman/vidhi-ai/issues/218)).
