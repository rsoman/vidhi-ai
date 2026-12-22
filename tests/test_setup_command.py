"""harness-init: the setup command (spec 003 AC5, AC7 to AC18).

Each test builds a real git repository in a temp folder and runs the command in it, with typed
answers coming from a Script and GitHub from FakeGh, so no terminal and no network are needed.
The project template, the generic rules and the version are the real ones from this checkout,
except where a test changes them on purpose.
"""

import io
import json
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

from tests.ghfake import FakeGh, good_ruleset
from vidhi.cli.setup import run
from vidhi.services.doctor import check_project

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules"
TEMPLATE = ROOT / "project-template"
VERSION = "0.2.0"
# A fake token in the environment: no output may ever show it (AC17).
FAKE_TOKEN = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"


class Script:
    """Typed answers: the answer whose key appears in the prompt (the longest key wins), else
    Enter (an empty line, which takes the default). Every prompt asked is kept, in order."""

    def __init__(self, answers: dict[str, str] | None = None) -> None:
        self.answers = answers or {}
        self.prompts: list[str] = []

    def __call__(self, prompt: str) -> str:
        """Answer one prompt."""
        self.prompts.append(prompt)
        keys = sorted((key for key in self.answers if key in prompt), key=len, reverse=True)
        return self.answers[keys[0]] if keys else ""


def _git(root: Path, *args: str) -> None:
    """Run git in root, failing the test on error."""
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """An existing Python project on GitHub as acme/shop: pyproject, src/, tests/, docs/adr/."""
    root = tmp_path / "shop"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "remote", "add", "origin", "https://github.com/acme/shop.git")
    (root / "pyproject.toml").write_text('[project]\nname = "shop"\n', encoding="utf-8")
    for folder in ("src/shop", "tests", "docs/adr"):
        (root / folder).mkdir(parents=True)
        (root / folder / "README.md").write_text("x\n", encoding="utf-8")
    return root


@pytest.fixture
def empty_repo(tmp_path: Path) -> Path:
    """A new, empty repository with no remote."""
    root = tmp_path / "new"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    return root


def _run(
    root: Path,
    script: Script | None = None,
    *args: str,
    gh: FakeGh | None = None,
    template: Path = TEMPLATE,
) -> tuple[int, str]:
    """Run harness-init in root; return its exit code and everything it printed."""
    out = io.StringIO()
    code = run(
        list(args),
        cwd=root,
        out=out,
        ask=script or Script(),
        gh=gh or FakeGh(),
        environ={"GITHUB_TOKEN": FAKE_TOKEN},
        template_dir=template,
        rules_dir=RULES,
        version=VERSION,
    )
    return code, out.getvalue()


def _snapshot(root: Path) -> dict[str, bytes]:
    """Every file under root except .git, with its bytes, to prove nothing changed."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".git" not in path.relative_to(root).parts
    }


YES_MANUAL = {"Write these files": "y", "GitHub settings": "manual", "Required checks": "none"}


# AC12 ------------------------------------------------------------------------------------------


@pytest.mark.spec003_AC12
def test_outside_a_git_repository_it_stops_and_writes_nothing(tmp_path: Path) -> None:
    folder = tmp_path / "plain"
    folder.mkdir()
    code, out = _run(folder, Script(YES_MANUAL))
    assert code == 2
    assert "not inside a git repository" in out
    assert list(folder.iterdir()) == []


@pytest.mark.spec003_AC12
def test_a_team_run_may_not_set_the_harness_up(repo: Path) -> None:
    """A role's gh calls would pass the guard's path checks, so the command refuses (ADR 0004)."""
    out = io.StringIO()
    code = run(
        [],
        cwd=repo,
        out=out,
        ask=Script(YES_MANUAL),
        gh=FakeGh(),
        environ={"HARNESS_ROLE": "engineer"},
        template_dir=TEMPLATE,
        rules_dir=RULES,
        version=VERSION,
    )
    assert code == 2
    assert "HARNESS_ROLE" in out.getvalue()
    assert not (repo / ".harness").exists()


# AC8 -------------------------------------------------------------------------------------------


@pytest.mark.spec003_AC8
def test_it_offers_what_it_found_as_the_defaults(repo: Path) -> None:
    script = Script(YES_MANUAL)
    _run(repo, script)
    asked = "\n".join(script.prompts)
    assert "Stack" in asked and "[python]" in asked
    assert "Test folders [tests/]" in asked
    assert "Protected areas [docs/adr/]" in asked
    assert "Approvers (GitHub logins) [acme]" in asked
    # The repository came from the remote, so it is not asked.
    assert "Repository" not in asked
    settings = tomllib.loads((repo / ".harness" / "project.toml").read_text("utf-8"))
    assert settings["project"]["repository"] == "acme/shop"
    assert settings["rules"]["stack"] == ["python"]
    assert settings["paths"]["tests"] == ["tests/"]
    assert settings["paths"]["forbidden"] == ["docs/adr/"]


@pytest.mark.spec003_AC8
def test_a_typescript_react_folder_one_level_down_is_suggested(repo: Path) -> None:
    web = repo / "frontend"
    web.mkdir()
    (web / "package.json").write_text(
        json.dumps({"dependencies": {"react": "^19"}, "devDependencies": {"typescript": "^5"}}),
        encoding="utf-8",
    )
    script = Script(YES_MANUAL)
    _run(repo, script)
    assert any("[python, typescript-react]" in prompt for prompt in script.prompts)


@pytest.mark.spec003_AC8
def test_an_empty_repository_asks_without_defaults_and_asks_for_the_repository(
    empty_repo: Path,
) -> None:
    script = Script(
        {
            "Repository": "acme/new",
            "Stack": "python",
            "Test folders": "tests/",
            "Protected areas": "none",
            "Approvers": "acme",
            **YES_MANUAL,
        }
    )
    code, out = _run(empty_repo, script)
    assert code == 0, out
    for name in ("Repository", "Stack", "Test folders", "Protected areas", "Approvers"):
        (prompt,) = [p for p in script.prompts if p.startswith(name)]
        assert "[" not in prompt.split("(available")[0].replace("(GitHub logins)", ""), prompt
    settings = tomllib.loads((empty_repo / ".harness" / "project.toml").read_text("utf-8"))
    assert settings["project"]["repository"] == "acme/new"
    assert settings["paths"]["forbidden"] == []


@pytest.mark.spec003_AC8
def test_an_empty_answer_without_a_default_is_asked_again(empty_repo: Path) -> None:
    answers = iter(["", "acme/new", "", "python", "tests/", "none", "acme", "y", "manual"])
    prompts: list[str] = []

    def ask(prompt: str) -> str:
        prompts.append(prompt)
        return next(answers, "")

    out = io.StringIO()
    code = run(
        [],
        cwd=empty_repo,
        out=out,
        ask=ask,
        gh=FakeGh(),
        environ={},
        template_dir=TEMPLATE,
        rules_dir=RULES,
        version=VERSION,
    )
    assert code == 0, out.getvalue()
    assert prompts[0].startswith("Repository") and prompts[1].startswith("Repository")


@pytest.mark.spec003_AC8
def test_a_stack_without_rules_is_refused_and_asked_again(repo: Path) -> None:
    answers = iter(["", "cobol", "python", "", "", "", "y", "manual"])
    out = io.StringIO()
    code = run(
        [],
        cwd=repo,
        out=out,
        ask=lambda prompt: next(answers, ""),
        gh=FakeGh(),
        environ={},
        template_dir=TEMPLATE,
        rules_dir=RULES,
        version=VERSION,
    )
    assert code == 0, out.getvalue()
    assert "No rules for stack 'cobol'" in out.getvalue()


# AC9 -------------------------------------------------------------------------------------------


@pytest.mark.spec003_AC9
def test_it_lists_every_file_before_writing(repo: Path) -> None:
    code, out = _run(repo, Script(YES_MANUAL))
    assert code == 0, out
    listing = out.split("Write these files")[0] if "Write these files" in out else out
    for path in TEMPLATE.rglob("*"):
        if path.is_file():
            assert path.relative_to(TEMPLATE).as_posix() in listing


@pytest.mark.spec003_AC9
def test_declining_leaves_the_folder_exactly_as_it_was(repo: Path) -> None:
    before = _snapshot(repo)
    code, out = _run(repo, Script({"Write these files": "n"}))
    assert code == 0
    assert "Nothing written" in out
    assert _snapshot(repo) == before


# AC7 -------------------------------------------------------------------------------------------


@pytest.mark.spec003_AC7
def test_every_version_in_the_written_files_is_the_commands_version(
    repo: Path, tmp_path: Path
) -> None:
    """Even a template stamped with another version is written with the command's own (C1)."""
    template = tmp_path / "template"
    shutil.copytree(TEMPLATE, template)
    for path in template.rglob("*"):
        if path.is_file():
            path.write_text(path.read_text("utf-8").replace("0.2.0", "0.0.7"), encoding="utf-8")
    code, out = _run(repo, Script(YES_MANUAL), template=template)
    assert code == 0, out
    written = "".join(
        p.read_text("utf-8") for p in (repo / ".harness").rglob("*") if p.is_file()
    ) + "".join(p.read_text("utf-8") for p in (repo / ".github").rglob("*") if p.is_file())
    written += (repo / ".claude" / "settings.json").read_text("utf-8")
    assert "0.0.7" not in written
    assert 'vidhi_version = "0.2.0"' in written
    assert '"ref": "v0.2.0"' in written
    assert "@v0.2.0" in written


@pytest.mark.spec003_AC7
def test_the_template_ships_inside_the_package() -> None:
    """uvx runs the built wheel, so the template must be bundled like the rules (C2)."""
    text = (ROOT / "pyproject.toml").read_text("utf-8")
    assert '"project-template" = "vidhi/_template"' in text
    assert 'harness-init = "vidhi.cli.setup:main"' in text


# AC10 ------------------------------------------------------------------------------------------

EXISTING_SETTINGS = (
    "{\n"
    '    "permissions": {\n'
    '        "allow": ["Bash(npm test)"]\n'
    "    },\n"
    '    "enabledPlugins": {\n'
    '        "other@market": true\n'
    "    }\n"
    "}\n"
)


@pytest.mark.spec003_AC10
def test_an_existing_settings_file_gets_the_harness_entries_and_keeps_its_own(repo: Path) -> None:
    settings = repo / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text(EXISTING_SETTINGS, encoding="utf-8")
    code, out = _run(repo, Script(YES_MANUAL))
    assert code == 0, out
    new = settings.read_text("utf-8")
    data = json.loads(new)
    assert data["permissions"] == {"allow": ["Bash(npm test)"]}
    assert data["enabledPlugins"] == {"other@market": True, "vidhi@vidhi": True}
    assert data["extraKnownMarketplaces"]["vidhi"]["source"]["ref"] == "v0.2.0"
    # Only insertions: every character of the old file is still there, in order (C3). (A line
    # can gain a comma at its end, so lines are not compared whole.)
    rest = iter(new)
    assert all(char in rest for char in EXISTING_SETTINGS)
    # The merged file was shown before the question.
    shown = out.split("Write these files")[0]
    assert '"vidhi@vidhi": true' in shown
    assert "merge" in shown


@pytest.mark.spec003_AC10
def test_a_crlf_settings_file_keeps_its_line_endings(repo: Path) -> None:
    settings = repo / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_bytes(EXISTING_SETTINGS.replace("\n", "\r\n").encode())
    _run(repo, Script(YES_MANUAL))
    raw = settings.read_bytes()
    assert b"\r\n" in raw
    assert b"\n" not in raw.replace(b"\r\n", b"")


@pytest.mark.spec003_AC10
def test_a_harness_owned_file_that_exists_is_left_as_it_is_and_named(repo: Path) -> None:
    forms = repo / ".github" / "ISSUE_TEMPLATE"
    forms.mkdir(parents=True)
    (forms / "bug.yml").write_text("name: Our bug form\n", encoding="utf-8")
    code, out = _run(repo, Script(YES_MANUAL))
    assert code == 0, out
    assert (forms / "bug.yml").read_text("utf-8") == "name: Our bug form\n"
    assert ".github/ISSUE_TEMPLATE/bug.yml" in out
    assert "left as it is" in out


@pytest.mark.spec003_AC10
def test_run_again_it_adds_only_what_is_missing(repo: Path) -> None:
    _run(repo, Script(YES_MANUAL))
    (repo / ".harness" / "rules" / "README.md").unlink()
    before = _snapshot(repo)
    code, out = _run(repo, Script(YES_MANUAL))
    assert code == 0, out
    after = _snapshot(repo)
    assert set(after) - set(before) == {".harness/rules/README.md"}
    assert all(after[path] == content for path, content in before.items())


@pytest.mark.spec003_AC10
def test_run_on_a_set_up_project_has_nothing_to_add(repo: Path) -> None:
    _run(repo, Script(YES_MANUAL))
    before = _snapshot(repo)
    script = Script(YES_MANUAL)
    code, out = _run(repo, script)
    assert code == 0, out
    assert "Nothing to add" in out
    assert not any("Write these files" in prompt for prompt in script.prompts)
    assert _snapshot(repo) == before


@pytest.mark.spec003_AC10
def test_an_existing_vidhi_pin_at_another_version_is_kept_and_named(repo: Path) -> None:
    settings = repo / ".claude" / "settings.json"
    settings.parent.mkdir()
    shutil.copy(TEMPLATE / ".claude" / "settings.json", settings)
    settings.write_text(settings.read_text("utf-8").replace("v0.2.0", "v0.0.5"), encoding="utf-8")
    code, out = _run(repo, Script(YES_MANUAL))
    assert '"ref": "v0.0.5"' in settings.read_text("utf-8")
    assert "v0.0.5" in out
    # The health check then names the difference, so the command does not pass.
    assert code == 1


# AC11 ------------------------------------------------------------------------------------------


@pytest.mark.spec003_AC11
def test_after_writing_the_health_check_runs_and_passes(repo: Path) -> None:
    code, out = _run(repo, Script(YES_MANUAL))
    assert code == 0, out
    assert "Health check" in out
    assert "vidhi 0.2.0 everywhere" in out
    assert check_project(repo, generic_dir=RULES, running_version=VERSION) == []


@pytest.mark.spec003_AC11
def test_an_empty_repository_passes_the_health_check_as_written(empty_repo: Path) -> None:
    script = Script(
        {
            "Repository": "acme/new",
            "Stack": "typescript-react",
            "Test folders": "web/src/",
            "Protected areas": "none",
            "Approvers": "acme, second",
            **YES_MANUAL,
        }
    )
    code, out = _run(empty_repo, script)
    assert code == 0, out
    assert check_project(empty_repo, generic_dir=RULES, running_version=VERSION) == []


# AC13 ------------------------------------------------------------------------------------------

ALL_ANSWERS = (
    "--no-input",
    "--repository=acme/new",
    "--id=new",
    "--stack=python",
    "--tests=tests/",
    "--protected=none",
    "--approvers=acme",
    "--checks=none",
    "--github=manual",
    "--yes",
)


@pytest.mark.spec003_AC13
def test_every_answer_given_up_front_means_no_question(empty_repo: Path) -> None:
    script = Script()
    code, out = _run(empty_repo, script, *ALL_ANSWERS)
    assert code == 0, out
    assert script.prompts == []
    assert (empty_repo / ".harness" / "project.toml").is_file()


@pytest.mark.spec003_AC13
@pytest.mark.parametrize("missing", ["--stack", "--approvers", "--github", "--yes"])
def test_a_missing_answer_stops_before_anything_is_written(empty_repo: Path, missing: str) -> None:
    args = [arg for arg in ALL_ANSWERS if not arg.startswith(missing)]
    script = Script()
    code, out = _run(empty_repo, script, *args)
    assert code == 2
    assert missing in out
    assert script.prompts == []
    assert _snapshot(empty_repo) == {}


@pytest.mark.spec003_AC13
def test_without_questions_a_found_default_is_taken_and_said(repo: Path) -> None:
    code, out = _run(repo, Script(), "--no-input", "--github=manual", "--yes")
    assert code == 0, out
    assert "Stack: python (found)" in out


# AC5 -------------------------------------------------------------------------------------------


@pytest.mark.spec003_AC5
def test_the_command_says_one_harness_version_per_computer(repo: Path) -> None:
    _, out = _run(repo, Script({"Write these files": "n"}))
    assert "every project on this computer must use the same harness version" in out


# AC14 ------------------------------------------------------------------------------------------


@pytest.mark.spec003_AC14
def test_by_hand_changes_nothing_on_github_and_names_the_guide_section(repo: Path) -> None:
    gh = FakeGh()
    code, out = _run(repo, Script(YES_MANUAL), gh=gh)
    assert code == 0, out
    assert [call for call in gh.calls if call[0] != "GET"] == []
    assert "docs/setup-guide.md#step-6-set-up-github" in out
    assert "HARNESS_OWNER" in out and "acme" in out


@pytest.mark.spec004_AC16
@pytest.mark.parametrize("choice", ["manual", "now"])
def test_both_ways_name_what_only_the_owner_sets_by_hand(repo: Path, choice: str) -> None:
    """The review's secrets are never set by the command, and the App ID is not asked for, so the
    command names them for the owner to add (spec 004 AC16, spec 003 AC17)."""
    script = Script({**YES_MANUAL, "GitHub settings": choice, "Agent App slug": "acme-team"})
    _, out = _run(repo, script, gh=FakeGh())
    reminder = out.split("Set by hand", 1)[1]
    names = ("VIDHI_AGENT_APP_ID", "CLAUDE_CODE_OAUTH_TOKEN", "VIDHI_AGENT_KEY")
    for name in (*names, "VIDHI_METRICS_KEY"):
        assert name in reminder, name
    assert "docs/setup-guide.md#step-6-set-up-github" in reminder


# AC15, AC16 ------------------------------------------------------------------------------------

NOW = {"Write these files": "y", "GitHub settings": "now", "Agent App slug": "acme-team"}


@pytest.mark.spec003_AC15
@pytest.mark.spec003_AC16
def test_applying_shows_each_change_and_asks_before_each(repo: Path) -> None:
    gh = FakeGh(variables={"HARNESS_OWNER": "someone-else"})
    script = Script({**NOW, "Apply": "y"})
    code, out = _run(repo, script, gh=gh)
    assert code == 0, out
    applies = [prompt for prompt in script.prompts if prompt.startswith("Apply")]
    assert len(applies) == 5
    assert "variable HARNESS_OWNER" in out and "today: someone-else" in out and "new: acme" in out
    assert "variable VIDHI_AGENT_SLUG" in out and "today: not set" in out
    assert "ruleset vidhi: default branch" in out
    assert gh.variables == {"HARNESS_OWNER": "acme", "VIDHI_AGENT_SLUG": "acme-team"}
    ruleset, metrics = gh.rulesets.values()
    assert metrics["name"] == "vidhi: metrics branch"
    assert gh.environments["vidhi-metrics"]["policies"] == {1: {"name": "main", "type": "branch"}}
    assert ruleset["conditions"]["ref_name"]["include"] == ["~DEFAULT_BRANCH"]
    assert ruleset["bypass_actors"] == [
        {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}
    ]
    types = {rule["type"]: rule.get("parameters", {}) for rule in ruleset["rules"]}
    assert types["pull_request"]["required_approving_review_count"] == 1
    contexts = {c["context"] for c in types["required_status_checks"]["required_status_checks"]}
    assert contexts == {"harness/walkthrough", "test-guard / test-guard"}
    assert "Made: 5" in out


@pytest.mark.spec003_AC15
def test_only_confirmed_changes_are_made_and_the_rest_are_listed_as_skipped(repo: Path) -> None:
    gh = FakeGh()
    script = Script({**NOW, "Apply: variable HARNESS_OWNER": "y", "Apply": "n"})
    code, out = _run(repo, script, gh=gh)
    assert code == 0, out
    assert gh.variables == {"HARNESS_OWNER": "acme"}
    assert gh.rulesets == {}
    assert "Made: 1" in out and "Skipped: 4" in out


@pytest.mark.spec003_AC15
def test_a_setting_that_already_matches_is_not_asked(repo: Path) -> None:
    gh = FakeGh(variables={"HARNESS_OWNER": "acme", "VIDHI_AGENT_SLUG": "acme-team"})
    script = Script({**NOW, "Apply": "y"})
    _run(repo, script, gh=gh)
    applies = [prompt for prompt in script.prompts if prompt.startswith("Apply")]
    assert applies == [
        "Apply: ruleset vidhi: default branch? [y/N]: ",
        "Apply: ruleset vidhi: metrics branch? [y/N]: ",
        "Apply: environment vidhi-metrics? [y/N]: ",
    ]


# AC17 ------------------------------------------------------------------------------------------


@pytest.mark.spec003_AC17
def test_no_token_reaches_the_screen_or_github(repo: Path) -> None:
    gh = FakeGh()
    _, out = _run(repo, Script({**NOW, "Apply": "y"}), gh=gh)
    assert FAKE_TOKEN not in out
    assert FAKE_TOKEN not in repr(gh.calls)
    assert not any("secrets" in path and method != "GET" for method, path, _ in gh.calls)
    for path in repo.rglob("*"):
        if path.is_file() and ".git" not in path.parts:
            assert FAKE_TOKEN not in path.read_text("utf-8", errors="replace")


@pytest.mark.spec003_AC17
def test_a_refusal_that_quotes_a_token_is_masked(repo: Path) -> None:
    gh = FakeGh(refuse={"POST repos/acme/shop/actions/variables": f"bad credentials {FAKE_TOKEN}"})
    _, out = _run(repo, Script({**NOW, "Apply": "y"}), gh=gh)
    assert FAKE_TOKEN not in out


# AC18 ------------------------------------------------------------------------------------------


@pytest.mark.spec003_AC18
def test_a_refused_change_is_named_with_its_reason_and_the_rest_are_kept(repo: Path) -> None:
    gh = FakeGh(refuse={"POST repos/acme/shop/rulesets": "Resource not accessible (HTTP 403)"})
    code, out = _run(repo, Script({**NOW, "Apply": "y"}), gh=gh)
    assert code == 1
    assert "Refused: ruleset vidhi: default branch: Resource not accessible (HTTP 403)" in out
    assert gh.variables == {"HARNESS_OWNER": "acme", "VIDHI_AGENT_SLUG": "acme-team"}
    # Run again with the right in place: only the missing change is asked and made.
    gh.refuse = {}
    script = Script({**NOW, "Apply": "y"})
    code, out = _run(repo, script, gh=gh)
    assert code == 0, out
    assert [p for p in script.prompts if p.startswith("Apply")] == [
        "Apply: ruleset vidhi: default branch? [y/N]: ",
        "Apply: ruleset vidhi: metrics branch? [y/N]: ",
    ]
    assert len(gh.rulesets) == 2


@pytest.mark.spec003_AC18
def test_gh_missing_is_named_and_points_to_the_guide(repo: Path) -> None:
    gh = FakeGh(refuse={"GET .*": "gh is not installed or not on PATH"})
    code, out = _run(repo, Script({**NOW, "Apply": "y"}), gh=gh)
    assert code == 1
    assert "gh is not installed or not on PATH" in out
    assert "docs/setup-guide.md#step-6-set-up-github" in out


# Spec 035: the project's own required checks -----------------------------------------------------

FOUND_CHECKS = ["CI / test", "test-guard / test-guard", "CI / lint"]


@pytest.mark.spec035_AC7
def test_it_offers_the_checks_found_on_the_default_branch(repo: Path) -> None:
    script = Script(YES_MANUAL)
    del script.answers["Required checks"]
    code, out = _run(repo, script, gh=FakeGh(check_runs=FOUND_CHECKS))
    assert code == 0, out
    (prompt,) = [p for p in script.prompts if p.startswith("Required checks")]
    # The harness's own check is not offered; the others are, in name order.
    assert "[CI / lint, CI / test]" in prompt
    settings = tomllib.loads((repo / ".harness" / "project.toml").read_text("utf-8"))
    assert settings["project"]["required_checks"] == ["CI / lint", "CI / test"]


@pytest.mark.spec035_AC7
def test_an_empty_repository_asks_for_the_checks_without_a_default(empty_repo: Path) -> None:
    script = Script(
        {
            "Repository": "acme/new",
            "Stack": "python",
            "Test folders": "tests/",
            "Protected areas": "none",
            "Approvers": "acme",
            "Required checks": "CI / test",
            **YES_MANUAL,
        }
    )
    code, out = _run(empty_repo, script)
    assert code == 0, out
    (prompt,) = [p for p in script.prompts if p.startswith("Required checks")]
    assert "[" not in prompt
    settings = tomllib.loads((empty_repo / ".harness" / "project.toml").read_text("utf-8"))
    assert settings["project"]["required_checks"] == ["CI / test"]


@pytest.mark.spec035_AC8
def test_the_checks_can_be_given_up_front(empty_repo: Path) -> None:
    args = [arg for arg in ALL_ANSWERS if not arg.startswith("--checks")]
    script = Script()
    code, out = _run(empty_repo, script, *args, "--checks=CI / test, CI / lint")
    assert code == 0, out
    assert script.prompts == []
    settings = tomllib.loads((empty_repo / ".harness" / "project.toml").read_text("utf-8"))
    assert settings["project"]["required_checks"] == ["CI / test", "CI / lint"]


@pytest.mark.spec035_AC8
def test_without_the_checks_and_without_questions_it_stops_before_writing(
    empty_repo: Path,
) -> None:
    args = [arg for arg in ALL_ANSWERS if not arg.startswith("--checks")]
    code, out = _run(empty_repo, Script(), *args)
    assert code == 2
    assert "--checks" in out
    assert _snapshot(empty_repo) == {}


@pytest.mark.spec035_AC9
def test_no_check_named_finishes_and_says_the_health_check_will_fail(repo: Path) -> None:
    code, out = _run(repo, Script(YES_MANUAL))
    assert code == 0, out
    assert "health check" in out and "fail until" in out
    settings = tomllib.loads((repo / ".harness" / "project.toml").read_text("utf-8"))
    assert settings["project"]["required_checks"] == []


@pytest.mark.spec035_AC9
def test_a_named_check_gives_no_such_warning(repo: Path) -> None:
    _, out = _run(repo, Script(YES_MANUAL), "--checks=CI / test")
    assert "fail until" not in out


@pytest.mark.spec035_AC10
def test_the_ruleset_asks_for_the_harness_checks_and_the_projects(repo: Path) -> None:
    gh = FakeGh()
    _run(repo, Script({**NOW, "Apply": "y"}), "--checks=CI / test", gh=gh)
    ruleset = next(r for r in gh.rulesets.values() if r["name"] == "vidhi: default branch")
    rule = next(r for r in ruleset["rules"] if r["type"] == "required_status_checks")
    contexts = [c["context"] for c in rule["parameters"]["required_status_checks"]]
    assert contexts == ["harness/walkthrough", "test-guard / test-guard", "CI / test"]


@pytest.mark.spec035_AC10
def test_a_check_the_ruleset_already_asks_for_is_kept(repo: Path) -> None:
    old = good_ruleset(("legacy / build",))
    old["name"] = "vidhi: default branch"
    gh = FakeGh(rulesets={7: old})
    _run(repo, Script({**NOW, "Apply": "y"}), "--checks=CI / test", gh=gh)
    rule = next(r for r in gh.rulesets[7]["rules"] if r["type"] == "required_status_checks")
    contexts = [c["context"] for c in rule["parameters"]["required_status_checks"]]
    assert contexts == [
        "harness/walkthrough",
        "test-guard / test-guard",
        "CI / test",
        "legacy / build",
    ]


@pytest.mark.spec035_AC10
def test_a_ruleset_that_already_asks_for_every_check_is_not_asked_again(repo: Path) -> None:
    ruleset = good_ruleset(("harness/walkthrough", "test-guard / test-guard", "CI / test"))
    ruleset["name"] = "vidhi: default branch"
    gh = FakeGh(rulesets={7: ruleset})
    script = Script({**NOW, "Apply": "y"})
    _run(repo, script, "--checks=CI / test", gh=gh)
    assert "Apply: ruleset vidhi: default branch? [y/N]: " not in script.prompts
