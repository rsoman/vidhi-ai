"""Runs, outside the container, a command the team asked for from inside it."""

import subprocess
import sys
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from vidhi.adapters.git import commit_id, run_git
from vidhi.adapters.git_bundle import take_bundle, work_copy
from vidhi.core.box_commands import PROGRAMS, BoxAnswer, BoxCall, command_key
from vidhi.core.constants import STEP_BRANCH_VARIABLE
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
    # One command at a time, so that two do not write the same record at once.
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def __call__(self, call: BoxCall) -> BoxAnswer:
        """Run the command on a copy of the container's commits."""
        with self._lock:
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
        if call.bundle:
            take_bundle(self.checkout, call.bundle)
        head = commit_id(self.checkout, call.head or "HEAD")
        with work_copy(self.checkout, head, self.settings_commit) as copy:
            answer = self._command(call, copy)
        if key == ("harness-github", "push") and answer.code == 0:
            self.branch = call.branch
        return answer

    def _push_refusal(self, branch: str) -> str:
        """Why the step may not push this branch, or ""."""
        if self.branch:
            return "" if branch == self.branch else f"this step works on {self.branch}."
        if not branch:
            return "check out a branch first."
        found = run_git(self.checkout, "ls-remote", "origin", f"refs/heads/{branch}")
        return f"{branch} exists already; make a new branch." if found.strip() else ""

    def _command(self, call: BoxCall, copy: Path) -> BoxAnswer:
        """Run the harness's own command in the copy, with the step's role and token."""
        env = {**self.env, "HARNESS_ROLE": self.role}
        env[STEP_BRANCH_VARIABLE] = self.branch or call.branch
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
