"""The setup guide and the release notes (spec 003 AC1 to AC6).

The guide is prose, so these tests pin what can be checked mechanically: its steps and their
parts, the facts it must state, and that it lists every GitHub setting a workflow of this version
reads (AC4, check C6). Whether it reads well is the owner's review.
"""

import re
from pathlib import Path

import pytest

from vidhi.services.github_settings import (
    OPTIONAL_VARIABLES,
    REQUIRED_SECRETS,
    REQUIRED_VARIABLES,
    SIGN_IN_SECRETS,
)
from vidhi.services.metrics_settings import ENVIRONMENT_SECRETS

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "setup-guide.md"
WORKFLOW_FOLDERS = (
    ROOT / ".github" / "workflows",
    ROOT / "project-template" / ".github" / "workflows",
)


def _guide() -> str:
    """The guide's text."""
    return GUIDE.read_text(encoding="utf-8")


def _steps() -> list[tuple[int, str, str]]:
    """(number, title, body) of each `## Step N: title` section, in file order."""
    parts = re.split(r"(?m)^## Step (\d+): (.+)$", _guide())
    return [(int(parts[i]), parts[i + 1], parts[i + 2]) for i in range(1, len(parts), 3)]


@pytest.mark.spec003_AC1
def test_the_guide_has_numbered_steps_in_order_ending_with_a_first_team_run() -> None:
    steps = _steps()
    assert [number for number, _, _ in steps] == list(range(1, len(steps) + 1))
    assert len(steps) >= 6
    assert "first team run" in steps[-1][1].lower()


@pytest.mark.spec003_AC1
def test_each_step_says_what_it_is_for_and_how_to_tell_it_worked() -> None:
    for number, title, body in _steps():
        assert "**What it is for:**" in body, f"step {number} {title}"
        assert "**It worked when:**" in body, f"step {number} {title}"


@pytest.mark.spec003_AC2
def test_the_guide_says_each_owner_creates_their_own_app_and_its_permissions() -> None:
    text = _guide()
    assert "your own agent App" in text
    for permission in ("Contents", "Issues", "Pull requests"):
        assert f"**{permission}**: read and write" in text
    assert "**Workflows**: no access" in text
    assert "webhook" in text.lower()
    assert "Only on this account's own projects" in text or "only on your own projects" in text


@pytest.mark.spec003_AC3
@pytest.mark.spec004_AC16
def test_the_key_stays_on_the_owners_computer_and_each_secret_names_its_workflow() -> None:
    """Spec 003 AC3: a secret goes to GitHub only when a workflow of this version needs it, and
    the guide names that workflow. Spec 004 makes review.yml the first such workflow."""
    text = _guide()
    assert "private key stays on your computer" in text
    assert "VIDHI_AGENT_KEY_FILE" in text
    assert set(REQUIRED_SECRETS) == {"VIDHI_AGENT_KEY"}
    assert set(SIGN_IN_SECRETS) == {"CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY"}
    review = (ROOT / ".github" / "workflows" / "review.yml").read_text(encoding="utf-8")
    table = text.split("### GitHub settings this version needs", 1)[1].split("\n## ", 1)[0]
    for name, what in {**REQUIRED_SECRETS, **SIGN_IN_SECRETS}.items():
        assert f"secrets.{name}" in review or f"{name}:\n        required" in review, name
        assert "review.yml" in what, name
        row = next(line for line in table.splitlines() if f"`{name}`" in line)
        assert "secret" in row and "`review.yml`" in row, row


@pytest.mark.spec003_AC4
def test_every_setting_a_workflow_reads_is_in_the_settings_and_the_guide() -> None:
    """A vars.X or secrets.X in any workflow must be listed (check C6)."""
    read: set[tuple[str, str]] = set()
    for folder in WORKFLOW_FOLDERS:
        for path in folder.glob("*.yml"):
            text = path.read_text(encoding="utf-8")
            read |= {("vars", name) for name in re.findall(r"\bvars\.([A-Z0-9_]+)", text)}
            read |= {("secrets", name) for name in re.findall(r"\bsecrets\.([A-Z0-9_]+)", text)}
    assert read, "the template workflows read at least the approvers"
    table = _guide().split("### GitHub settings this version needs", 1)[1].split("\n## ", 1)[0]
    for kind, name in sorted(read):
        listed = (
            {**REQUIRED_VARIABLES, **OPTIONAL_VARIABLES}
            if kind == "vars"
            else {**REQUIRED_SECRETS, **SIGN_IN_SECRETS, **ENVIRONMENT_SECRETS}
        )
        assert name in listed, f"{kind}.{name} is read by a workflow but not in ghsettings"
        assert f"`{name}`" in table, f"{kind}.{name} is read by a workflow but not in the guide"


@pytest.mark.spec003_AC5
def test_the_guide_says_one_harness_version_per_computer() -> None:
    text = _guide()
    assert "every project on this computer must use the same harness version" in text
    assert "moving one project to another version means moving them all" in text


@pytest.mark.spec003_AC6
def test_the_release_notes_point_to_the_guide_instead_of_repeating_it() -> None:
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    sections = re.split(r"(?m)^## ", changelog)[1:]
    assert sections
    for section in sections:
        assert "docs/setup-guide.md" in section, section.splitlines()[0]
    # The steps themselves live only in the guide: no notes ask for a key as a secret.
    assert "VIDHI_AGENT_KEY`" not in changelog
    assert "VIDHI_AGENT_APP_ID` as the variable" not in changelog
