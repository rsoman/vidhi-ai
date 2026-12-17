"""The reusable workflows a project calls (ADR 0001 section 5). Checked as text: no YAML library
is part of the stack, and these checks only need a few exact lines.
"""

import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"


def _version() -> str:
    """vidhi's version from pyproject.toml, the one every stamped workflow must name."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


@pytest.mark.AC12
@pytest.mark.spec001_AC27
def test_test_guard_workflow_runs_the_secret_scan_and_the_guard_on_the_pr() -> None:
    text = (WORKFLOWS / "test-guard.yml").read_text(encoding="utf-8")
    assert "workflow_call:" in text
    assert 'harness-secret-scan --base "$BASE_SHA"' in text
    assert 'harness-test-guard --pr "$PR_NUMBER" --base "$BASE_SHA"' in text
    # Values from the event or the caller reach the shell only through env, never inline.
    for line in text.splitlines():
        if line.strip().startswith("run:") or line.strip().startswith("uvx"):
            assert "${{" not in line


def test_every_workflow_checks_out_vidhi_at_its_own_version() -> None:
    """A stamped version that differs from the package would run another harness (ADR 0001 s5)."""
    for path in WORKFLOWS.glob("*.yml"):
        text = path.read_text(encoding="utf-8")
        for block in re.findall(r"repository: rsoman/vidhi-ai\s+ref: (.+)", text):
            if block == "${{ inputs.vidhi_ref }}":
                # The version comes from an input whose default is this version.
                assert f'default: "v{_version()}"' in text, path.name
            else:
                assert block == f"v{_version()}", path.name


@pytest.mark.AC23
def test_walkthrough_workflow_posts_the_status_for_the_pr() -> None:
    """walkthrough.yml is reusable and runs harness-walkthrough-check with values only via env."""
    text = (WORKFLOWS / "walkthrough.yml").read_text(encoding="utf-8")
    assert "workflow_call:" in text
    assert 'harness-walkthrough-check --pr "$PR_NUMBER"' in text
    assert "HARNESS_OWNER: ${{ inputs.approvers }}" in text
    for line in text.splitlines():
        if line.strip().startswith("run:") or line.strip().startswith("uvx"):
            assert "${{" not in line


@pytest.mark.spec001_AC3
def test_test_guard_workflow_runs_harness_doctor_in_the_project() -> None:
    """Version drift fails the project's checks before merge (spec 001 AC3)."""
    text = (WORKFLOWS / "test-guard.yml").read_text(encoding="utf-8")
    assert 'uvx --from "$RUNNER_TEMP/vidhi" harness-doctor' in text
