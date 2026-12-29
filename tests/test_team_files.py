"""Checks on the plugin's own files: manifest, hooks, agents, skills, rules and the project
template (spec 001 AC1, AC5, AC9, AC29; spec 002 AC2, AC24, AC36; ADR 0001 sections 1, 2, 4, 5).

These read the real repository files, not the example project, because the files themselves are
what the ACs are about. Ported from vaikhari-ai PR 65 test_team_files.py, with the plugin layout.
Read as text or JSON only: no YAML library (it would be new tech, CLAUDE.md rule 4).
"""

import io
import json
import re
import shutil
import tomllib
from pathlib import Path

import pytest

from vidhi.cli.rules import run_cli
from vidhi.core.file_reach import FILE_TOOLS
from vidhi.core.project import load_project
from vidhi.core.rules import resolve_rules
from vidhi.core.steps import STEP_ROLES

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
ROLES = ("product-owner", "designer", "engineer", "lead-engineer", "qa")
# The harness runs one step itself, so it has no skill.
TEAM_STEPS = sorted(set(STEP_ROLES) - {"page-status"})
COMMANDS = (*TEAM_STEPS, "run")
MERGE = re.compile(r"gh pr merge|/merge\b|merge_method|auto_?merge|mergePullRequest", re.IGNORECASE)
# Vaikhari paths and names that must not survive the port (ADR 0001 section 2).
VAIKHARI = re.compile(
    r"\.claude/agents|docs/conventions|uv run --project harness|spec 014|ADR 0006|Vaikhari"
    r"|tutor|D0004",
    re.IGNORECASE,
)
LAUNCHER = f"${{CLAUDE_PLUGIN_DATA}}/venv-{VERSION}/Scripts/harness-hook.exe"


def _json(path: Path) -> dict[str, object]:
    """Read one JSON file from the repository as a dict."""
    return json.loads(path.read_text(encoding="utf-8"))


def _team_files() -> list[Path]:
    """Every file an agent run reads or a project copies."""
    folders = ("agents", "skills", "hooks", "rules", "templates", "project-template")
    return [path for folder in folders for path in (ROOT / folder).rglob("*") if path.is_file()]


def test_the_plugin_and_marketplace_are_both_vidhi_at_this_version() -> None:
    plugin = _json(ROOT / ".claude-plugin" / "plugin.json")
    assert plugin["name"] == "vidhi"
    assert plugin["version"] == VERSION
    market = _json(ROOT / ".claude-plugin" / "marketplace.json")
    assert market["name"] == "vidhi"
    assert market["plugins"] == [
        {"name": "vidhi", "source": "./", "description": plugin["description"]}
    ]


def test_every_hook_runs_without_a_shell_and_the_guard_blocks_when_it_fails() -> None:
    """Exec form everywhere (ADR 0001 section 2); the launcher path names this version."""
    hooks = _json(ROOT / "hooks" / "hooks.json")["hooks"]
    assert isinstance(hooks, dict)
    after = ("PostToolUse", "PostToolUseFailure", "PostToolBatch")
    assert set(hooks) == {"PreToolUse", "UserPromptExpansion", "SessionStart", *after}
    for event in ("PreToolUse", "UserPromptExpansion", *after):
        (entry,) = hooks[event]
        if event in ("PostToolUse", "PostToolUseFailure"):
            assert set(entry["matcher"].split("|")) == FILE_TOOLS, "only file tools hold a freeze"
        else:
            assert "matcher" not in entry, "the guard sees every tool call and every command"
        assert entry["hooks"] == [
            {"type": "command", "command": LAUNCHER, "args": [], "onFailure": "block"}
        ]
    (start,) = hooks["SessionStart"]
    (hook,) = start["hooks"]
    assert hook["command"] == "uvx"
    assert hook["args"] == ["--from", "${CLAUDE_PLUGIN_ROOT}", "harness-hook"]


@pytest.mark.parametrize("role", ROLES)
def test_each_role_has_an_agent_file_that_loads_its_rules(role: str) -> None:
    text = (ROOT / "agents" / f"{role}.md").read_text(encoding="utf-8")
    assert f"name: {role}" in text
    assert "## How I write" in text
    assert f"harness-rules show {role}" in text


@pytest.mark.parametrize("command", COMMANDS)
def test_each_command_has_a_skill(command: str) -> None:
    text = (ROOT / "skills" / command / "SKILL.md").read_text(encoding="utf-8")
    assert f"name: {command}" in text
    assert "disable-model-invocation: true" in text, "only harness-step or the owner starts it"


@pytest.mark.parametrize("step", TEAM_STEPS)
def test_each_step_skill_first_checks_its_role_and_loads_its_rules(step: str) -> None:
    """Spec 001 AC29: the skill refuses without the role, even if the hook did not fire."""
    role = STEP_ROLES[step]
    text = (ROOT / "skills" / step / "SKILL.md").read_text(encoding="utf-8")
    body = text.split("---", 2)[2]
    # The numbered item 1, joined across its wrapped lines.
    first_step = " ".join(body.split("\n1. ", 1)[1].split("\n2. ", 1)[0].split())
    expected = f'uvx --from "${{CLAUDE_PLUGIN_ROOT}}" harness-rules show {role} --step'
    assert expected in first_step
    assert f"agents/{role}.md" in text or f"Act as the {role}" in text


def test_the_run_skill_belongs_to_the_owners_session() -> None:
    text = (ROOT / "skills" / "run" / "SKILL.md").read_text(encoding="utf-8")
    assert "harness-step" in text
    assert "--step" not in text


def test_the_walkthrough_marker_names_the_full_head_sha() -> None:
    text = (ROOT / "skills" / "walkthrough" / "SKILL.md").read_text(encoding="utf-8")
    assert "head=<the full 40-character head sha>" in text


def test_nothing_the_team_runs_can_merge() -> None:
    files = [*_team_files(), *(ROOT / ".github" / "workflows").glob("*.yml")]
    offenders = [str(f.relative_to(ROOT)) for f in files if MERGE.search(f.read_text("utf-8"))]
    assert offenders == []


def test_no_vaikhari_path_or_name_survives_the_port() -> None:
    offenders = [
        f"{f.relative_to(ROOT)}: {match.group(0)}"
        for f in _team_files()
        for match in [VAIKHARI.search(f.read_text("utf-8"))]
        if match
    ]
    assert offenders == []


def test_team_files_use_no_em_dash_and_lf_endings() -> None:
    """vidhi-ai CLAUDE.md rule 7, and the writing rule every agent follows."""
    for path in _team_files():
        data = path.read_bytes()
        assert b"\r\n" not in data, path
        assert "—" not in data.decode("utf-8"), path


def test_the_generic_rules_cover_every_role_and_both_stacks(tmp_path: Path) -> None:
    """Spec 001 AC5; the readable-code rule is a core rule (ADR 0003, section 9 amendments)."""
    shutil.copytree(ROOT / "project-template", tmp_path, dirs_exist_ok=True)
    for role in ROLES:
        names = [
            rule.name
            for rule in resolve_rules(
                ROOT / "rules", tmp_path, ("python", "typescript-react"), role
            )
        ]
        assert f"roles/{role}.md" in names
        assert {"core/writing.md", "core/readable-code.md", "core/testing.md"} <= set(names)
        assert {"stack/python.md", "stack/typescript-react.md"} <= set(names)
    always_on = (ROOT / "rules" / "always-on.md").read_text(encoding="utf-8")
    assert "em dash" in always_on
    assert "emoji" in always_on


def test_the_project_template_is_a_valid_project_on_this_version(tmp_path: Path) -> None:
    """Spec 001 AC1: a project copies these files and nothing else."""
    shutil.copytree(ROOT / "project-template", tmp_path, dirs_exist_ok=True)
    project = load_project(tmp_path)
    assert project.vidhi_version == VERSION
    settings = _json(tmp_path / ".claude" / "settings.json")
    market = settings["extraKnownMarketplaces"]
    assert isinstance(market, dict)
    assert market["vidhi"]["source"] == {
        "source": "github",
        "repo": "rsoman/vidhi-ai",
        "ref": f"v{VERSION}",
    }
    assert settings["enabledPlugins"] == {"vidhi@vidhi": True}
    callers = sorted((tmp_path / ".github" / "workflows").glob("vidhi-*.yml"))
    assert [c.name for c in callers] == [
        "vidhi-architecture.yml",
        "vidhi-metrics.yml",
        "vidhi-pipeline.yml",
        "vidhi-review.yml",
        "vidhi-test-guard.yml",
    ]
    for caller in callers:
        uses = re.findall(r"uses: rsoman/vidhi-ai/\S+@(\S+)", caller.read_text("utf-8"))
        assert uses == [f"v{VERSION}"], caller.name


def test_the_template_rules_show_for_every_role(tmp_path: Path) -> None:
    """Spec 001 AC8 on a fresh project: harness-rules show works out of the box."""
    shutil.copytree(ROOT / "project-template", tmp_path, dirs_exist_ok=True)
    for role in ROLES:
        out, err = io.StringIO(), io.StringIO()
        code = run_cli(["show", role], out, err, generic_dir=ROOT / "rules", project_root=tmp_path)
        assert code == 0, err.getvalue()


@pytest.mark.parametrize(
    ("form", "required"),
    [
        ("feature.yml", ("who", "must_haves")),
        ("bug.yml", ("steps", "expected", "actual")),
    ],
)
def test_issue_forms_require_the_essential_fields(form: str, required: tuple[str, ...]) -> None:
    """Spec 002 AC2: each essential field's block says `required: true` (read as text)."""
    path = ROOT / "project-template" / ".github" / "ISSUE_TEMPLATE" / form
    blocks = re.split(r"\n  - type: ", path.read_text(encoding="utf-8"))
    for field in required:
        block = next((b for b in blocks if re.search(rf"\n    id: {field}\n", b)), "")
        assert "required: true" in block, f"{form}: {field} is not required"


@pytest.mark.parametrize("name", ["spec.md", "plan.md", "adr.md", "walkthrough.md"])
def test_the_document_templates_exist(name: str) -> None:
    assert (ROOT / "templates" / name).read_text(encoding="utf-8").startswith("# ")
