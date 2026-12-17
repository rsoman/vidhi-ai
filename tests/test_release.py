"""One version for everything a release contains, and release notes from the changelog (spec 001
AC18; ADR 0001 section 7).

The version is written in several files, because no GitHub or Claude Code context can give it to
a workflow or a hook at run time. These tests keep them in step: the real repository must agree
with itself, and the bump that a release PR runs must reach every place.
"""

import shutil
from pathlib import Path

import pytest

from vidhi.release import ReleaseError, bump, notes, stamped_versions

ROOT = Path(__file__).resolve().parents[1]
STAMPED = (
    "pyproject.toml",
    ".claude-plugin/plugin.json",
    "hooks/hooks.json",
    ".github/workflows/architecture.yml",
    ".github/workflows/metrics.yml",
    ".github/workflows/review.yml",
    ".github/workflows/step.yml",
    ".github/workflows/test-guard.yml",
    ".github/workflows/walkthrough.yml",
    ".harness/project.toml",
    "project-template/.harness/project.toml",
    "project-template/.claude/settings.json",
    "project-template/.github/workflows/vidhi-architecture.yml",
    "project-template/.github/workflows/vidhi-metrics.yml",
    "project-template/.github/workflows/vidhi-pipeline.yml",
    "project-template/.github/workflows/vidhi-review.yml",
    "project-template/.github/workflows/vidhi-test-guard.yml",
    "project-template/.github/workflows/vidhi-walkthrough.yml",
)


def test_every_stamped_place_names_the_same_version() -> None:
    found = stamped_versions(ROOT)
    assert {path for path, _ in found} == set(STAMPED)
    assert {version for _, version in found} == {"0.1.0"}


def test_a_bump_reaches_every_stamped_place(tmp_path: Path) -> None:
    for name in STAMPED:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, tmp_path / name)
    changed = bump(tmp_path, "0.2.0")
    assert sorted(changed) == sorted(STAMPED)
    assert {version for _, version in stamped_versions(tmp_path)} == {"0.2.0"}
    hooks = (tmp_path / "hooks" / "hooks.json").read_text(encoding="utf-8")
    assert "venv-0.2.0/Scripts/harness-hook.exe" in hooks
    assert "0.1.0" not in hooks


def test_a_bump_refuses_a_version_that_is_not_semver(tmp_path: Path) -> None:
    with pytest.raises(ReleaseError, match=r"X\.Y\.Z"):
        bump(tmp_path, "v0.2")


CHANGELOG = """# Changelog

## 0.2.0 (2026-12-20)

### Breaking

- Renamed a setting.

### Upgrade

1. Change the pins.

## 0.1.0 (2026-12-14)

- First release.
"""


def test_the_release_notes_are_the_versions_own_section() -> None:
    text = notes(CHANGELOG, "0.2.0")
    assert text.startswith("### Breaking")
    assert "Change the pins." in text
    assert "First release" not in text
    assert notes(CHANGELOG, "0.1.0") == "- First release."


def test_a_version_without_notes_cannot_be_released() -> None:
    with pytest.raises(ReleaseError, match=r"0\.3\.0"):
        notes(CHANGELOG, "0.3.0")


def test_the_changelog_has_notes_for_this_version() -> None:
    """The release PR must say what changed and how to upgrade (spec 001 AC18)."""
    text = notes((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), "0.1.0")
    assert "Upgrade" in text


def test_the_release_workflow_tags_from_the_package_version() -> None:
    """Read as text: no YAML library (CLAUDE.md rule 4)."""
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "branches: [main]" in text
    assert "contents: write" in text
    assert "python -m vidhi.release check" in text
    assert 'python -m vidhi.release notes "$VERSION"' in text
    for line in text.splitlines():
        if line.strip().startswith("run:"):
            assert "${{" not in line, line
