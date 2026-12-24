"""Tells whether Claude will take no more work, so the pipeline stops for every issue."""

import re

from vidhi.adapters.claude_cli import Claude, ClaudeOutput, result_message
from vidhi.core.run_record import outcome_of
from vidhi.services.run_step import ClaudeRun

# What Claude says when it will take no more work: a refused token or key, or a reached limit.
# Inferred from Claude Code's messages, not a documented contract.
NO_MORE_WORK = re.compile(
    r"invalid api key|oauth token|authentication_error|failed to authenticate|run /login"
    r"|credit balance is too low|spend(?:ing)? limit"
    r"|usage limit|hit your (?:[\w-]+ )?limit|limit reached|rate_limit_error",
    re.IGNORECASE,
)


def refused_work(run: ClaudeRun[Claude]) -> bool:
    """Whether the run failed because Claude will take no more work."""
    last: ClaudeOutput | None = getattr(run.claude, "last", None)
    if last is None:
        return False
    # Only what Claude said about the run, never the transcript, which quotes files and comments.
    result = result_message(last.stdout) or {}
    # A run Claude finished cleanly was not refused, whatever its words.
    if result and outcome_of(result) == "ok":
        return False
    return bool(NO_MORE_WORK.search(last.stderr + str(result.get("result", ""))))
