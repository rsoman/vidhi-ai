"""Each finding names the step that caused it (spec 038).

GitHub is FakeGitHub. The skill texts are read as files, since they tell the reviewer to name the
root step.
"""

import json
from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub
from vidhi.core.commands import ROOT
from vidhi.core.context import PrContext
from vidhi.core.ledger import Finding, Ledger, LedgerError, save_ledger
from vidhi.core.outcome import Outcome
from vidhi.core.pr_record import PrRecord
from vidhi.core.project import load_project
from vidhi.services.export import pr_export
from vidhi.services.metrics import COLUMNS, build_row
from vidhi.services.owner_commands import add_findings, apply_owner_commands, load_ledger

ROOT_DIR = Path(__file__).resolve().parent.parent
OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})
STEPS = ("spec", "design", "plan", "tests", "code", "unknown")
# A spec or plan step is kept only with the line it points to.
LINES = {"spec": "specs/012-name.md:4", "plan": "docs/plans/012-name.md:31"}
SKILLS = ("review", "review-tests", "bug-check", "qa", "spec-review")


def _data(finding_id: str = "R1", **more: object) -> dict[str, object]:
    """The JSON an agent hands over for one finding."""
    return {
        "id": finding_id, "step": "review", "round": 1, "blocking": True, "confidence": "high",
        "rule": "AC1", "file": None, "line_start": None, "line_end": None, "evidence": "e",
        **more,
    }  # fmt: skip


def _finding(finding_id: str = "R1", status: str = "open", **more: object) -> Finding:
    """One finding of the ledger, with this status."""
    finding = Finding.from_dict(_data(finding_id, **more))
    return Finding.from_dict({**_data(finding_id, **more), "status": status}) if status else finding


def _github(*findings: Finding) -> FakeGitHub:
    """A fake PR 7 whose ledger holds these findings."""
    github = FakeGitHub()
    save_ledger(github, pr=7, ledger=Ledger(findings), project="example")
    return github


def _context(github: FakeGitHub, example_repo: Path) -> PrContext[FakeGitHub]:
    """The example project, the fake GitHub and who counts."""
    return PrContext(load_project(example_repo), github, APPROVERS, TRUSTED)


def _root(github: FakeGitHub, example_repo: Path, finding_id: str = "R1") -> str:
    """The root step of one finding as the ledger comment holds it."""
    return load_ledger(github, load_project(example_repo), 7).get(finding_id).root_step


def _replies(github: FakeGitHub) -> list[str]:
    """The harness's answers to commands."""
    return [c.body for c in github.stored if "<!-- harness-command" in c.body]


# AC1: the reviewer names it ---------------------------------------------------------------------


@pytest.mark.spec038_AC1
@pytest.mark.parametrize("step", STEPS)
def test_a_finding_keeps_the_root_step_its_reviewer_names(step: str, example_repo: Path) -> None:
    github = FakeGitHub()
    outcome = add_findings(
        _context(github, example_repo),
        pr=7,
        findings_json=json.dumps([_data(root_step=step, root_line=LINES.get(step, ""))]),
        changed={},
    )
    finding = load_ledger(github, load_project(example_repo), 7).get("R1")
    assert outcome.code == 0
    assert (finding.root_step, finding.root_set_by) == (step, "reviewer")


@pytest.mark.spec038_AC1
def test_a_reviewer_cannot_claim_an_approver_set_the_step(example_repo: Path) -> None:
    github = FakeGitHub()
    add_findings(
        _context(github, example_repo),
        pr=7,
        findings_json=json.dumps([_data(root_step="code", root_set_by="approver")]),
        changed={},
    )
    assert load_ledger(github, load_project(example_repo), 7).get("R1").root_set_by == "reviewer"


@pytest.mark.spec038_AC1
@pytest.mark.parametrize("skill", SKILLS)
def test_every_reviewing_skill_tells_the_reviewer_to_name_the_root_step(skill: str) -> None:
    text = (ROOT_DIR / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    assert "root_step" in text


# AC2: no step, or a wrong one, is unknown ---------------------------------------------------------


@pytest.mark.spec038_AC2
@pytest.mark.parametrize("given", [{}, {"root_step": "somewhere"}, {"root_step": ""}])
def test_a_missing_or_unlisted_root_step_is_saved_as_unknown(
    given: dict[str, str], example_repo: Path
) -> None:
    github = FakeGitHub()
    outcome = add_findings(
        _context(github, example_repo),
        pr=7,
        findings_json=json.dumps([_data(**given)]),
        changed={},
    )
    assert outcome.code == 0
    assert _root(github, example_repo) == "unknown"


@pytest.mark.spec038_AC2
def test_a_root_step_that_is_not_text_is_saved_as_unknown() -> None:
    assert Finding.from_dict(_data(root_step=3)).root_step == "unknown"


# AC3: an approver corrects it ---------------------------------------------------------------------


@pytest.mark.spec038_AC3
@pytest.mark.parametrize("status", ["open", "accepted", "disputed", "resolved", "dismissed"])
def test_an_approver_changes_the_root_step_of_a_finding_in_any_status(
    status: str, example_repo: Path
) -> None:
    history = {"open": (), "accepted": ("open",), "disputed": ("open",)}
    history |= {"resolved": ("open", "accepted"), "dismissed": ("open", "disputed")}
    finding = Finding.from_dict({**_data(), "status": status, "history": list(history[status])})
    github = _github(finding)
    github.post_as(OWNER, "/root R1 plan")
    apply_owner_commands(_context(github, example_repo), pr=7)
    changed = load_ledger(github, load_project(example_repo), 7).get("R1")
    assert (changed.root_step, changed.root_set_by) == ("plan", "approver")
    assert changed == Finding.from_dict(
        {**finding.__dict__, "history": list(finding.history), "root_step": "plan",
         "root_set_by": "approver"}
    )  # fmt: skip


@pytest.mark.spec038_AC3
def test_the_ledger_changes_only_the_root_step_and_who_set_it() -> None:
    before = Ledger((_finding("R1"), _finding("R2")))
    after = before.set_root("R1", "tests", by="approver")
    assert after.get("R2") == before.get("R2")
    first = after.get("R1")
    assert (first.root_step, first.root_set_by) == ("tests", "approver")
    assert (first.status, first.note, first.reply, first.blocking) == ("open", "", "", True)


# AC4: only an approver writing themselves ---------------------------------------------------------


@pytest.mark.spec038_AC4
@pytest.mark.parametrize(
    ("author", "body"),
    [
        ("mallory", "/root R1 plan"),
        (BOT, "/root R1 plan"),
        (OWNER, "/root R1 plan\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_"),
    ],
)
def test_the_command_from_anyone_else_changes_nothing_and_gets_a_reply(
    author: str, body: str, example_repo: Path
) -> None:
    github = _github(_finding("R1", root_step="code"))
    github.post_as(author, body)
    apply_owner_commands(_context(github, example_repo), pr=7)
    assert _root(github, example_repo) == "code"
    assert any("Ignored `/root R1 plan`" in reply for reply in _replies(github))


@pytest.mark.spec038_AC4
def test_a_team_role_cannot_post_the_command() -> None:
    from vidhi.core.guard import OWNER_COMMAND

    assert OWNER_COMMAND.search('gh pr comment 4 --body "/root R3 plan"')
    assert ROOT.takes_ids


# AC5: a wrong id or step --------------------------------------------------------------------------


@pytest.mark.spec038_AC5
def test_an_unknown_id_changes_nothing_and_the_reply_lists_the_ids_and_steps(
    example_repo: Path,
) -> None:
    github = _github(_finding("R1"), _finding("T2"))
    github.post_as(OWNER, "/root R9 plan")
    apply_owner_commands(_context(github, example_repo), pr=7)
    (reply,) = [r for r in _replies(github) if "R9" in r]
    assert "R1" in reply and "T2" in reply
    assert all(step in reply for step in STEPS)
    assert _root(github, example_repo) == "unknown"


@pytest.mark.spec038_AC5
@pytest.mark.parametrize("body", ["/root R1 elsewhere", "/root R1", "/root"])
def test_an_unknown_or_missing_step_changes_nothing_and_the_reply_lists_the_steps(
    body: str, example_repo: Path
) -> None:
    github = _github(_finding("R1", root_step="code"))
    github.post_as(OWNER, body)
    apply_owner_commands(_context(github, example_repo), pr=7)
    (reply,) = _replies(github)
    assert all(step in reply for step in STEPS)
    assert _root(github, example_repo) == "code"


@pytest.mark.spec038_AC5
def test_the_ledger_refuses_a_step_that_is_not_listed() -> None:
    with pytest.raises(LedgerError, match="somewhere"):
        Ledger((_finding("R1"),)).set_root("R1", "somewhere", by="approver")


# AC6: once, and the latest wins -------------------------------------------------------------------


@pytest.mark.spec038_AC6
def test_a_command_is_answered_once(example_repo: Path) -> None:
    github = _github(_finding("R1"))
    github.post_as(OWNER, "/root R1 tests")
    context = _context(github, example_repo)
    apply_owner_commands(context, pr=7)
    apply_owner_commands(context, pr=7)
    assert len(_replies(github)) == 1
    assert _root(github, example_repo) == "tests"


@pytest.mark.spec038_AC6
def test_of_two_commands_on_one_finding_the_latest_wins(example_repo: Path) -> None:
    github = _github(_finding("R1"))
    github.post_as(OWNER, "/root R1 plan")
    github.post_as(OWNER, "/root R1 code")
    apply_owner_commands(_context(github, example_repo), pr=7)
    assert _root(github, example_repo) == "code"
    assert any("replaced" in reply for reply in _replies(github))


@pytest.mark.spec038_AC6
def test_one_comment_corrects_only_the_finding_it_names(example_repo: Path) -> None:
    github = _github(_finding("R1"), _finding("R2"))
    github.post_as(OWNER, "/root R2 spec")
    apply_owner_commands(_context(github, example_repo), pr=7)
    assert (_root(github, example_repo, "R1"), _root(github, example_repo, "R2")) == (
        "unknown",
        "spec",
    )


# AC7: an old finding ------------------------------------------------------------------------------


@pytest.mark.spec038_AC7
def test_a_finding_saved_before_this_change_reads_as_unknown(example_repo: Path) -> None:
    old = {k: v for k, v in _data().items() if k != "root_step"}
    github = FakeGitHub()
    github.create_comment(
        7,
        "<!-- harness-ledger v1 project=example -->\n**Finding ledger**\n\n"
        f"```json\n{json.dumps([old])}\n```",
    )
    finding = load_ledger(github, load_project(example_repo), 7).get("R1")
    assert (finding.root_step, finding.root_set_by) == ("unknown", "reviewer")


# AC8: the weekly counts ---------------------------------------------------------------------------


def _row(*findings: Finding) -> dict[str, str]:
    """The weekly row of a PR whose ledger holds these findings."""
    github = _github(*findings)
    pr = PrRecord(
        number=7, title="t", state="merged", labels=("owner:ai",),
        created_at="2026-12-01T10:00:00Z", merged_at="2026-12-01T12:00:00Z",
        additions=1, deletions=1, comments=tuple(github.comments(7)), commit_dates=(),
        first_commit_checks=(), spec_text=None,
    )  # fmt: skip
    return build_row(pr, project="example", approvers=APPROVERS, trusted=TRUSTED, escaped={})


@pytest.mark.spec038_AC8
def test_the_weekly_row_counts_findings_per_root_step() -> None:
    row = _row(
        _finding("R1", root_step="plan"),
        _finding("R2", root_step="plan"),
        _finding("Q1", root_step="code"),
        _finding("T1"),
    )
    counts = {step: row[f"findings_root_{step}"] for step in STEPS}
    assert counts == {"spec": "0", "design": "0", "plan": "2", "tests": "0", "code": "1",
                      "unknown": "1"}  # fmt: skip


@pytest.mark.spec038_AC8
def test_a_dismissed_finding_is_left_out_of_the_counts() -> None:
    dismissed = Finding.from_dict(
        {**_data("R2", root_step="plan"), "status": "dismissed", "history": ["open", "disputed"]}
    )
    row = _row(_finding("R1", root_step="plan"), dismissed)
    assert row["findings_root_plan"] == "1"


@pytest.mark.spec038_AC8
def test_a_pr_with_no_findings_counts_zero_in_every_step() -> None:
    row = _row()
    assert [row[f"findings_root_{step}"] for step in STEPS] == ["0"] * 6
    assert all(f"findings_root_{step}" in COLUMNS for step in STEPS)


# AC9: the export ----------------------------------------------------------------------------------


@pytest.mark.spec038_AC9
def test_the_export_gives_each_root_step_and_who_set_it(example_repo: Path) -> None:
    github = _github(_finding("R1", root_step="tests"), _finding("R2", root_step="code"))
    github.post_as(OWNER, "/root R2 plan")
    apply_owner_commands(_context(github, example_repo), pr=7)
    pr = PrRecord(
        number=7, title="t", state="open", labels=(), created_at="", merged_at=None,
        additions=0, deletions=0, comments=tuple(github.comments(7)), commit_dates=(),
        first_commit_checks=(), spec_text=None,
    )  # fmt: skip
    lines, _ = pr_export(
        pr, project="example", approvers=APPROVERS, trusted=TRUSTED, outcome=Outcome()
    )
    found = {line["id"]: (line["root_step"], line["root_set_by"]) for line in lines}
    assert found == {"R1": ("tests", "reviewer"), "R2": ("plan", "approver")}
