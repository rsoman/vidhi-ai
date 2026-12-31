"""The step for the setup pull request."""

from collections.abc import Mapping
from typing import Any, cast

from vidhi.adapters.github_cli import reason
from vidhi.core.guided_setup import DONE, Found, State
from vidhi.services.guided_setup.context import APPROVERS, NOT_FOUND, SETTINGS, Context
from vidhi.services.setup_files import SetupError


def open_setup_pull(context: Context) -> tuple[int, str] | None:
    """The number and address of an open pull request that brings the settings file. Only one
    made on a branch of this repository counts, so a stranger's is never offered."""
    repository = context.repository
    listed = context.gh.api("GET", f"repos/{repository}/pulls?state=open&per_page=100")
    if not listed.ok:
        raise SetupError(f"Could not list the pull requests: {reason(listed)}")
    for pull in cast(list[dict[str, Any]], listed.data or []):
        head = cast(dict[str, Any], pull.get("head") or {})
        source = cast(dict[str, Any], head.get("repo") or {})
        if str(source.get("full_name", "")).lower() != repository.lower():
            continue
        number = int(pull["number"])
        files = context.gh.api("GET", f"repos/{repository}/pulls/{number}/files?per_page=100")
        names = [str(item.get("filename")) for item in cast(list[dict[str, Any]], files.data or [])]
        if SETTINGS in names:
            return number, str(pull.get("html_url", ""))
    return None


class PullRequestStep:
    """The harness's files on the default branch."""

    id = "setup-pull-request"
    title = "setup pull request"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when merged, listed while open, else how to open it."""
        repository = self.context.repository
        result = self.context.gh.api("GET", f"repos/{repository}/contents/{SETTINGS}")
        if result.ok:
            return DONE
        if result.status != NOT_FOUND:
            return Found(State.OWNER, f"Could not read {repository}: {reason(result)}")
        try:
            pull = open_setup_pull(self.context)
        except SetupError as error:
            return Found(State.OWNER, str(error))
        if pull:
            return Found(State.LEFT, f"Review and merge the setup pull request: {pull[1]}")
        approver = self.context.saved().get(APPROVERS, "you")
        return Found(
            State.OWNER,
            f"Open the setup pull request, for {approver} to merge:\n"
            "  git switch -c vidhi-setup\n"
            f"  git add {' '.join(self._files())}\n"
            '  git commit -m "Set up vidhi"\n'
            "  git push -u origin vidhi-setup\n"
            "  gh pr create --fill",
        )

    def apply(self, answers: Mapping[str, str]) -> str:
        """The owner opens the pull request."""
        return ""

    def _files(self) -> list[str]:
        """The files the harness's template holds, as they are in the project."""
        template = self.context.template_dir
        names = sorted(
            p.relative_to(template).as_posix() for p in template.rglob("*") if p.is_file()
        )
        return [name for name in names if (self.context.root / name).is_file()]
