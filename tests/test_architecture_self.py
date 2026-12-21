"""The architecture review runs on vidhi-ai itself: its own project file, and its own code as the
harness version."""

import re
from pathlib import Path

import pytest

from vidhi.adapters.git import tracked_files
from vidhi.core.architecture_review import source_files
from vidhi.core.project import load_project

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = (ROOT / ".github" / "workflows" / "architecture.yml").read_text(encoding="utf-8")
OWN_CALLER = ROOT / ".github" / "workflows" / "vidhi-architecture.yml"


@pytest.mark.spec014_AC1
def test_vidhi_ai_has_a_project_file_the_review_can_read() -> None:
    project = load_project(ROOT)
    assert project.id == "vidhi-ai"
    assert project.repository == "rsoman/vidhi-ai"
    assert project.owner_variable == "HARNESS_OWNER"


def test_the_review_of_vidhi_ai_reads_its_python_source() -> None:
    project = load_project(ROOT)
    files = source_files(tracked_files(ROOT), project.secrets)
    assert "src/vidhi/core/steps.py" in files


def test_every_checkout_of_vidhi_takes_its_version_from_one_input() -> None:
    pins = re.findall(r"repository: rsoman/vidhi-ai\n\s+ref: (.+)", WORKFLOW)
    assert len(pins) == 4
    assert set(pins) == {"${{ inputs.vidhi_ref }}"}
    assert re.search(r'vidhi_ref:\n(?:.*\n){1,4}?\s+default: "v\d+\.\d+\.\d+"', WORKFLOW)


def test_vidhi_ai_calls_its_own_workflow_at_its_own_commit() -> None:
    text = OWN_CALLER.read_text(encoding="utf-8")
    assert "uses: ./.github/workflows/architecture.yml" in text
    assert "vidhi_ref: ${{ github.sha }}" in text
    for trigger in ("workflow_dispatch", "issue_comment"):
        assert trigger in text
    assert "pull_request_target" not in text
