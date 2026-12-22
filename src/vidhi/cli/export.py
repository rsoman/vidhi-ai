"""harness-export: writes run records and findings as one JSON line each.

GITHUB_TOKEN=$(gh auth token) HARNESS_OWNER=<login> VIDHI_AGENT_SLUG=<slug> harness-export
"""

from vidhi.cli.metrics import command_setup
from vidhi.cli.output import finish
from vidhi.services.export import run_export


def main() -> None:
    """Run harness-export. Exit 0 ok, 1 failed, 2 setup missing."""
    project, owners, trusted, source = command_setup("harness-export")
    out = project.root / ".harness" / "metrics" / "export.jsonl"
    finish(run_export(source, project=project, approvers=owners, trusted=trusted, out=out))
