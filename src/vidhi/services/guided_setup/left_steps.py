"""What setup lists at the end: it cannot be finished yet, or nothing can check it."""

from collections.abc import Iterator, Mapping
from typing import Any, cast

from vidhi.core.guided_setup import Found, State, Step
from vidhi.services.guided_setup.context import SETTINGS, Context
from vidhi.services.metrics_settings import CALLER, ENVIRONMENT, SECRET

REVIEW_CALLER = ".github/workflows/vidhi-review.yml"


class _Left:
    """Something that cannot be finished yet, or that nothing can check."""

    def __init__(self, step_id: str, text: str) -> None:
        """Keep what is left to do."""
        self.id = self.title = step_id
        self.text = text

    def look(self, answers: Mapping[str, str]) -> Found:
        """Always listed, never holding setup up."""
        return Found(State.LEFT, self.text)

    def apply(self, answers: Mapping[str, str]) -> str:
        """Nothing to make."""
        return ""


class LeftSteps:
    """What setup lists at the end."""

    def __init__(self, context: Context) -> None:
        """Keep what the steps read."""
        self.context = context

    def steps(self) -> Iterator[Step]:
        """One entry for each thing still to do."""
        project = self.context.project()
        if project is None:
            return
        if project.branch_rules != "off" and not project.required_checks:
            yield _Left(
                "checks",
                f"Name your project's own test check in required_checks in {SETTINGS}.",
            )
        if self._metrics_key_missing():
            yield _Left(
                "metrics-key",
                f"Add the weekly metrics key: {self.context.guide('the-weekly-metrics-run')}",
            )
        repo = self.context.gh.api("GET", f"repos/{self.context.repository}")
        public = repo.ok and not cast(dict[str, Any], repo.data).get("private", False)
        if public and self.context.has_file(REVIEW_CALLER):
            yield _Left(
                "actions-policy",
                "A public repository needs an Actions policy for the automatic review. Setup "
                "cannot check it: "
                + self.context.guide("a-public-repository-allow-the-automatic-review"),
            )

    def _metrics_key_missing(self) -> bool:
        """Whether the metrics run is set up and its key is not there."""
        if not self.context.has_file(CALLER):
            return False
        path = f"repos/{self.context.repository}/environments/{ENVIRONMENT}/secrets"
        result = self.context.gh.api("GET", path)
        data = cast(dict[str, Any], result.data) if result.ok else {}
        return SECRET not in [str(item["name"]) for item in data.get("secrets", [])]
