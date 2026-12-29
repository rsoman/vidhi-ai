"""Runs, outside the container, a command the team asked for from inside it."""

import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from vidhi.adapters.git import commit_id, run_git
from vidhi.adapters.git_bundle import quiet_git, take_bundle, work_copy
from vidhi.core.box_commands import PROGRAMS, BoxAnswer, BoxCall, command_key
from vidhi.core.constants import ISOLATE_VARIABLE, STEP_BRANCH_VARIABLE
from vidhi.core.secret_scan import mask

# How long one command may take: proving a bug fix runs tests, which can be slow.
COMMAND_SECONDS = 45 * 60
# Commands that act on the branch of the step.
ON_THE_BRANCH = (("harness-github", "open"), ("harness-github", "describe"))


@dataclass
class HostCommands:
    """The commands of one step: the harness's checkout, the step's role and its branch."""

    checkout: Path
    role: str
    # The default branch's commit when the step started; settings are read from it.
    settings_commit: str
    env: Mapping[str, str] = field(repr=False)
    # The step's branch, or empty until the step makes a new one.
    branch: str = ""

    def __call__(self, call: BoxCall) -> BoxAnswer:
        """Run the command on a copy of the container's commits."""
        try:
            return self._run(call)
        except subprocess.TimeoutExpired:
            return _refused("The command took too long and was stopped.")
        except (subprocess.CalledProcessError, OSError, ValueError) as error:
            said = getattr(error, "stderr", None) or error
            return _refused(f"The command could not be run: {str(said).strip()}")

    def _run(self, call: BoxCall) -> BoxAnswer:
        """Check the branch, take the commits, and run the command in a copy of them."""
        key = command_key(call.program, call.args)
        if key == ("harness-github", "push"):
            refusal = self._push_refusal(call.branch)
            if refusal:
                return _refused(f"Not pushed: {refusal}")
        if key in ON_THE_BRANCH and (not self.branch or call.branch != self.branch):
            return _refused("Refused: push the step's branch first.")
        quiet = quiet_git(self.checkout, self.env)
        if call.bundle:
            take_bundle(self.checkout, call.bundle, quiet)
        head = commit_id(self.checkout, call.head or "HEAD")
        with work_copy(self.checkout, head, self.settings_commit, quiet) as copy:
            answer = self._command(call, copy)
        # A push that only showed its help also ends well, so the server is asked.
        if key == ("harness-github", "push") and self._on_server(call.branch) == head:
            self.branch = call.branch
        return answer

    def _push_refusal(self, branch: str) -> str:
        """Why the step may not push this branch, or ""."""
        if self.branch:
            return "" if branch == self.branch else f"this step works on {self.branch}."
        if not branch:
            return "check out a branch first."
        if self._on_server(branch):
            return f"{branch} exists already; make a new branch."
        return ""

    def _on_server(self, branch: str) -> str:
        """The commit the branch holds on the server, or "" when there is no such branch."""
        ref = f"refs/heads/{branch}"
        # The step's own git settings carry the token a private repository asks for.
        found = run_git(self.checkout, "ls-remote", "origin", ref, added_env=dict(self.env))
        return found.split()[0] if found.strip() else ""

    def _environment(self, call: BoxCall) -> dict[str, str]:
        """What the command runs with: the step's role and branch, tests in containers, and git
        that starts nothing for the team's files."""
        env = {**self.env, **quiet_git(self.checkout, self.env)}
        env["HARNESS_ROLE"], env[ISOLATE_VARIABLE] = self.role, "1"
        env[STEP_BRANCH_VARIABLE] = self.branch or call.branch
        return env

    def _command(self, call: BoxCall, copy: Path) -> BoxAnswer:
        """Run the harness's own command in the copy, with the step's role and token."""
        env = self._environment(call)
        start = "import sys; from {0} import main; sys.argv[0] = {1!r}; main()"
        # -P keeps the copy's own folders out of what Python imports.
        program = start.format(PROGRAMS[call.program][0], call.program)
        command = [sys.executable, "-P", "-c", program, *call.args]
        done = subprocess.run(  # noqa: S603 (no shell; the program is one of the harness's own)
            command,
            cwd=copy,
            env=env,
            input=call.input.encode("utf-8", errors="replace"),
            capture_output=True,
            timeout=COMMAND_SECONDS,
            check=False,
        )
        known = [value for name, value in env.items() if name.endswith("TOKEN")]
        out, err = (mask(s.decode("utf-8", "replace"), known) for s in (done.stdout, done.stderr))
        return BoxAnswer(done.returncode, out, err)


def _refused(reason: str) -> BoxAnswer:
    """An answer that says why nothing was done."""
    return BoxAnswer(1, "", f"{reason}\n")
