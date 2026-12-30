"""The release notes tell an owner that the team's commands now run in a container."""

import re
from pathlib import Path

from vidhi.core.release_notes import must_do

NOTES = Path(__file__).resolve().parents[1] / "CHANGELOG.md"


def section() -> str:
    """The notes of version 0.3.0."""
    text = NOTES.read_text(encoding="utf-8")
    return re.split(r"(?m)^## ", text.split("\n## 0.3.0", 1)[1])[0]


def test_the_container_is_marked_as_a_breaking_change_with_its_upgrade_steps() -> None:
    """The move command shows the owner the image, the list and the fixed values."""
    shown = " ".join(must_do(section()).split())

    assert "Breaking" in shown
    for needed in ("container", "[tests] image", "every kind of test", "[network] allowed"):
        assert needed in shown, needed
    assert "same value" in shown


def test_the_notes_no_longer_say_the_team_can_read_the_keys() -> None:
    """What waited for the container is done in this version."""
    words = " ".join(section().split())

    assert "can still read the keys" not in words
    assert "do not have them until issue #221" not in words
