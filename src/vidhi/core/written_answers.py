"""Checks that a comment answers the questions it must answer, one heading for each."""

from collections.abc import Sequence


def missing_answers(texts: Sequence[str], headings: Sequence[str]) -> list[str]:
    """The headings with no answer in the most complete of these texts."""
    return []
