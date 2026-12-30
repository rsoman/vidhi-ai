"""Checks that a comment answers the questions it must answer, one heading for each."""

import re
from collections.abc import Sequence


def missing_answers(texts: Sequence[str], headings: Sequence[str]) -> list[str]:
    """The headings with no answer in the most complete of these texts."""
    found = [[h for h in headings if not _answered(text, h)] for text in texts]
    return min(found, key=len, default=list(headings))


def _answered(text: str, heading: str) -> bool:
    """Whether the text has this heading with words under it, up to the next heading."""
    return bool(answer(text, heading))


def answer(text: str, heading: str) -> str:
    """The words under this heading, up to the next heading, or ""."""
    pattern = rf"^#+[ \t]+{re.escape(heading)}(?::[^\n]*)?[ \t]*\r?$(.*?)(?=^#+[ \t]|\Z)"
    section = re.search(pattern, text, re.MULTILINE | re.DOTALL | re.IGNORECASE)
    if section is None:
        return ""
    # A hidden line is not an answer.
    return re.sub(r"<!--.*?-->", "", section.group(1), flags=re.DOTALL).strip()
