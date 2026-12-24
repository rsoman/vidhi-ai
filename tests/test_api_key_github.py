"""Setting up an API key on GitHub: workflows pass it on, and a wrong setup stops early."""

import re
from pathlib import Path

import pytest

from vidhi.core.claude_sign_in import BOTH, MISSING, secret_problem
from vidhi.services import sign_in
from vidhi.services.architecture_settings import missing_settings as architecture_missing
from vidhi.services.doctor import diagnose
from vidhi.services.review import missing_settings as review_missing
from vidhi.services.sign_in import key_conflict

from .test_doctor import RULES, project

__all__ = ["project"]

ROOT = Path(__file__).parent.parent
SUBSCRIPTION = "CLAUDE_CODE_OAUTH_TOKEN"
KEY = "ANTHROPIC_API_KEY"
WORKFLOWS = sorted(
    [
        *(ROOT / ".github" / "workflows").glob("*.yml"),
        *(ROOT / "project-template" / ".github" / "workflows").glob("*.yml"),
    ]
)
# The steps that must know which secrets are set but run no Claude.
EARLY_STEPS = ("Accept", "Claim", "Say what was left undone")


def _presence(name: str) -> str:
    """The workflow line that says whether a secret is set, without its value."""
    return f"{name}: ${{{{ secrets.{name} != '' && 'set' || '' }}}}"


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: path.name)
def test_every_place_that_gets_the_token_also_gets_the_key(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    declared = len(re.findall(rf"^ +{SUBSCRIPTION}:", text, re.MULTILINE))
    assert len(re.findall(rf"^ +{KEY}:", text, re.MULTILINE)) == declared


def test_the_steps_without_claude_learn_only_whether_each_is_set() -> None:
    text = (ROOT / ".github" / "workflows" / "step.yml").read_text(encoding="utf-8")
    for name in EARLY_STEPS:
        step = text.split(f"- name: {name}\n")[1].split("run:")[0]
        assert _presence(SUBSCRIPTION) in step
        assert _presence(KEY) in step


BASE = {"VIDHI_AGENT_KEY": "pem", "VIDHI_AGENT_APP_ID": "1", "HARNESS_OWNER": "owner"}
NONE_SET = f"secret {SUBSCRIPTION} or secret {KEY}"
TWO_SET = f"secret {SUBSCRIPTION} and secret {KEY} (keep only one)"


@pytest.mark.parametrize(
    ("given", "problem"),
    [
        ({}, NONE_SET),
        ({SUBSCRIPTION: "t"}, ""),
        ({KEY: "k"}, ""),
        ({SUBSCRIPTION: " ", KEY: ""}, NONE_SET),
        ({SUBSCRIPTION: "t", KEY: "k"}, TWO_SET),
    ],
)
def test_exactly_one_of_the_two_secrets_is_needed(given: dict[str, str], problem: str) -> None:
    named = [problem] if problem else []
    assert secret_problem(given) == problem
    assert review_missing({**BASE, **given}) == named
    assert architecture_missing({**BASE, **given}, claude=True) == named


def test_a_job_without_claude_needs_neither() -> None:
    assert architecture_missing(BASE, claude=False) == []


def _saved(method: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Pretend Claude Code on this computer is signed in the given way."""
    monkeypatch.setattr(sign_in, "SAVED", lambda environ: method)


@pytest.mark.parametrize(
    ("environ", "saved", "installed", "problem"),
    [
        ({}, "none", True, ""),
        ({SUBSCRIPTION: "t"}, "none", True, ""),
        ({KEY: "k", SUBSCRIPTION: "t"}, "none", False, BOTH),
        ({KEY: "k"}, "claude.ai", True, BOTH),
        ({KEY: "k"}, "none", True, ""),
        ({KEY: "k"}, "claude.ai", False, ""),
        ({KEY: "k", "CI": "true"}, "claude.ai", True, ""),
        ({KEY: "k", "GITHUB_ACTIONS": "true"}, "claude.ai", True, ""),
    ],
)
def test_the_health_check_stops_a_key_beside_a_subscription(
    environ: dict[str, str],
    saved: str,
    installed: bool,
    problem: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _saved(saved, monkeypatch)
    assert key_conflict(environ, installed=installed) == problem


def test_the_missing_message_names_both_and_the_workflow_files() -> None:
    assert SUBSCRIPTION in MISSING and KEY in MISSING and "workflow files" in MISSING


def test_the_health_check_does_not_also_say_all_is_well(project: Path) -> None:
    outcome = diagnose(project, generic_dir=RULES, running_version="0.2.0", key_problem=BOTH)
    assert outcome.code == 1
    assert "vidhi 0.2.0 everywhere" not in outcome.stdout
