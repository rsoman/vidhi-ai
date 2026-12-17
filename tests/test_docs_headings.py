"""A heading appears once in each page of docs/system: a bad merge that pastes a section twice is
caught here instead of by a reader."""

import re
from collections import Counter
from pathlib import Path

import pytest

PAGES = sorted((Path(__file__).resolve().parent.parent / "docs" / "system").glob("*.md"))


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_no_section_heading_appears_twice(page: Path) -> None:
    headings = re.findall(r"(?m)^#{2,3} .+$", page.read_text(encoding="utf-8"))
    repeated = [heading for heading, count in Counter(headings).items() if count > 1]
    assert repeated == []
