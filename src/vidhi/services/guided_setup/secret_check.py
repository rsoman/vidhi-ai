"""The secret search of what would be pushed, and the owner's answer about each finding."""

from collections.abc import Mapping

from vidhi.core.guided_setup import Found, Question, State
from vidhi.services.guided_setup.context import Context
from vidhi.services.history_search import (
    Finding,
    new_folder_tree,
    search_history,
    search_new_folder,
)

NOT_LIVE = "not live"


class SecretCheck:
    """Searches what would be pushed and holds the push until every finding is dealt with."""

    def __init__(self, context: Context) -> None:
        """Keep what the search reads."""
        self.context = context

    def search(self, head: str) -> tuple[str, list[Finding]]:
        """Search the commits up to head, or the files of a first commit when there is none.
        Gives the searched tree of a first commit, else "", and the findings."""
        if head:
            return "", search_history(self.context.root)
        tree = new_folder_tree(self.context.root)
        return tree, search_new_folder(self.context.root, tree)

    def open_question(self, found: list[Finding], answers: Mapping[str, str]) -> Found | None:
        """What to show while a finding is not confirmed as not live, or None when all are."""
        if all(answers.get(f"confirm_{f.id}") == NOT_LIVE for f in found):
            return None
        left = [f for f in found if answers.get(f"confirm_{f.id}") != NOT_LIVE]
        lines = [
            f"Secret found: {f.kind} at {f.file} line {f.line} in commit {f.commit}." for f in left
        ]
        lines.append(
            "Nothing was pushed. Remove it from the history, or confirm it is not a live key."
        )
        unanswered = [f for f in left if f"confirm_{f.id}" not in answers]
        if not unanswered:
            lines.append("Then run `vidhi init` again.")
            return Found(State.OWNER, "\n".join(lines))
        first = unanswered[0]
        label = (
            f"{first.file} line {first.line}: type '{NOT_LIVE}' only if it is not a live key "
            "(else 'keep')"
        )
        return Found(State.ASK, "\n".join(lines), (Question(f"confirm_{first.id}", label),))
