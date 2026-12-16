"""Keeps the two metrics files on their branch and writes the run's summary.

Why a module of its own: on GitHub this is the only part that runs where the write key is, so it
and everything it imports use the standard library alone. Nothing has to be installed there.
"""

from pathlib import Path

from vidhi.adapters.git_branch import PublishError, publish_files
from vidhi.core.outcome import Outcome

# The files a run writes under .harness/metrics, and the names they have on the branch.
FILES = ("prs.csv", "export.jsonl")


def publish(outcome: Outcome, repo: Path, branch: str, message: str) -> None:
    """Commit the run's two files to the branch and say what happened; a refusal fails the
    outcome."""
    folder = repo / ".harness" / "metrics"
    try:
        changed = publish_files(repo, branch, {name: folder / name for name in FILES}, message)
    except (PublishError, OSError) as error:
        outcome.warn(f"Branch {branch} unchanged: {error}")
        outcome.code = 1
        return
    outcome.say(
        f"Published to {branch}." if changed else f"Nothing changed, so no commit on {branch}."
    )


def append_summary(summary: Path, outcome: Outcome) -> None:
    """Add the run's lines to the summary file as a markdown list, keeping what is there."""
    title = "## vidhi metrics" + ("" if outcome.code == 0 else ": failed")
    lines = [f"- {line.text.strip()}" for line in outcome.lines]
    with summary.open("a", encoding="utf-8") as file:
        file.write("\n".join([title, "", *lines, ""]))
