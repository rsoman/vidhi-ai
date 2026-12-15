"""Merging the harness's entries into an existing .claude/settings.json (spec 003 AC10, check C3).

The merge inserts text and never re-serialises the file, so every byte the project had stays.
These tests try the shapes a hand-written settings file can take.
"""

import json

import pytest

from vidhi.services.setup_files import SetupError, merge_settings

VIDHI_SOURCE = {"source": "github", "repo": "rsoman/vidhi-ai", "ref": "v0.2.0"}


def _is_subsequence(old: str, new: str) -> bool:
    """Whether every character of old appears in new, in order: the merge only inserted."""
    rest = iter(new)
    return all(char in rest for char in old)


@pytest.mark.spec003_AC10
@pytest.mark.parametrize(
    "text",
    [
        "{}",
        "{}\n",
        '{"model": "opus"}',
        '{\n  "model": "opus"\n}\n',
        '{\n\t"hooks": {"Stop": [{"hooks": []}]},\n\t"note": "a } and a { inside"\n}\n',
        '{\n  "extraKnownMarketplaces": {},\n  "enabledPlugins": {}\n}\n',
        '{\n  "extraKnownMarketplaces": {\n    "other": {"source": {"source": "github", '
        '"repo": "a/b"}}\n  },\n  "enabledPlugins": {"x@other": false}\n}\n',
        '{"esc": "quote \\" and backslash \\\\", "n": [1, 2.5, true, null]}',
    ],
)
def test_the_merge_only_inserts_and_adds_both_entries(text: str) -> None:
    new, _ = merge_settings(text, "0.2.0")
    assert _is_subsequence(text, new)
    old_data, new_data = json.loads(text), json.loads(new)
    assert new_data["extraKnownMarketplaces"]["vidhi"] == {"source": VIDHI_SOURCE}
    assert new_data["enabledPlugins"]["vidhi@vidhi"] is True
    for key, value in old_data.items():
        if key not in ("extraKnownMarketplaces", "enabledPlugins"):
            assert new_data[key] == value
        else:
            assert value.items() <= new_data[key].items()


@pytest.mark.spec003_AC10
def test_a_file_that_has_both_entries_is_unchanged() -> None:
    text, _ = merge_settings("{}", "0.2.0")
    again, notes = merge_settings(text, "0.2.0")
    assert again == text
    assert notes == []


@pytest.mark.spec003_AC10
def test_a_disabled_vidhi_plugin_is_kept_and_named() -> None:
    text = '{"enabledPlugins": {"vidhi@vidhi": false}}'
    new, notes = merge_settings(text, "0.2.0")
    assert json.loads(new)["enabledPlugins"]["vidhi@vidhi"] is False
    assert any("vidhi@vidhi" in note for note in notes)


@pytest.mark.spec003_AC10
@pytest.mark.parametrize("text", ["", "[]", "{", '{"a": 1} trailing', '{"enabledPlugins": []}'])
def test_a_file_it_cannot_merge_stops_with_a_reason(text: str) -> None:
    with pytest.raises(SetupError, match=r"\.claude/settings\.json"):
        merge_settings(text, "0.2.0")
