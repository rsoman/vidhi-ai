"""`harness-export`: writes run records and findings as JSON Lines, for evals.

    GITHUB_TOKEN=$(gh auth token) HARNESS_OWNER=<login> VIDHI_AGENT_SLUG=<slug> harness-export

It uses the same setup as harness-metrics (vidhi.cli.metrics.command_setup); the work itself is in
vidhi.services.export.
"""

from vidhi.cli.metrics import command_setup
from vidhi.cli.output import finish
from vidhi.services.export import run_export


def main() -> None:
    """Console entry point `harness-export`: writes `.harness/metrics/export.jsonl`.

    Exit 0 ok, 1 failed, 2 setup missing.
    """
    project, owners, trusted, source = command_setup("harness-export")
    out = project.root / ".harness" / "metrics" / "export.jsonl"
    finish(run_export(source, project=project, approvers=owners, trusted=trusted, out=out))
