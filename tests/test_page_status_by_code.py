"""The harness marks product page rows as built, with no Claude run (spec 049)."""

import json
from dataclasses import replace
from pathlib import Path

import httpx
import pytest

from tests.fakes import BOT, FakeGitHub
from tests.test_pipeline_moves import CHECKED, HEAD, finding, run
from vidhi.adapters.github_rest import GitHubClient
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.ledger import Ledger, save_ledger
from vidhi.core.page_status import mark_built
from vidhi.core.pipeline import next_move
from vidhi.core.project import Project, load_project
from vidhi.services.run_step import ClaudeRun, run_step

ROOT = Path(__file__).resolve().parent.parent
APPROVERS = frozenset({"the-owner"})
TRUSTED = frozenset({BOT, "the-owner"})
A, B = "docs/product/a.md", "docs/product/b.md"
HEADING = "# Page\n\n| ID | Criterion | Source | Status |\n|---|---|---|---|\n"
NO_PAGE = (
    "No product page names spec 050. Ask the product owner to add its rows, or merge without them."
)


def _row(row_id: str, source: str, status: str) -> str:
    """One row of a product page."""
    return f"| {row_id} | Planned words \\| stay planned. | {source} | {status} |\n"


def _link(spec: str, acs: str = "AC1") -> str:
    """A source cell that names a spec's criteria."""
    return f"[spec {spec} {acs}](../../specs/{spec}-x.md#acceptance-criteria)"


@pytest.mark.spec049_AC4
@pytest.mark.spec049_AC6
@pytest.mark.parametrize("ending", ["\n", "\r\n"])
def test_only_the_status_words_of_the_specs_rows_change(ending: str) -> None:
    before = HEADING + _row("X-1", _link("050"), "planned") + _row("X-2", _link("051"), "planned")
    before += _row("X-3", _link("050", "AC2 to AC4"), "planned") + "\nplanned |"
    other = HEADING + _row("Y-1", _link("050", "AC5, AC6"), "planned")
    pages = {A: before.replace("\n", ending), B: other.replace("\n", ending)}
    result = mark_built(pages, specs=["050"], bugs=())
    assert result.changed == ("X-1", "X-3", "Y-1")
    assert result.notes == ()
    after = before.replace(
        _row("X-1", _link("050"), "planned"), _row("X-1", _link("050"), "built")
    ).replace(
        _row("X-3", _link("050", "AC2 to AC4"), "planned"),
        _row("X-3", _link("050", "AC2 to AC4"), "built"),
    )
    assert result.pages[A] == after.replace("\n", ending)
    assert set(result.pages) == {A, B}


@pytest.mark.spec049_AC5
def test_a_bugs_row_is_marked_built() -> None:
    rows = [
        _row("X-1", _link("001"), "not yet working (bug [#12](https://x/issues/12))"),
        _row("X-2", _link("001"), "not yet working (bug #120)"),
        _row("X-3", _link("001"), "not yet working (bug #12, #13)"),
        _row("X-4", _link("001"), "built, see #12"),
    ]
    result = mark_built({A: HEADING + "".join(rows)}, specs=[], bugs=(12,))
    assert result.changed == ("X-1",)
    assert result.pages[A] == HEADING + _row("X-1", _link("001"), "built") + "".join(rows[1:])
    assert len(result.notes) == 1
    assert "X-3" in result.notes[0]


@pytest.mark.spec049_AC5
def test_nothing_changes_when_every_row_is_built() -> None:
    result = mark_built(
        {A: HEADING + _row("X-1", _link("050"), "built")}, specs=["050"], bugs=(12,)
    )
    assert (result.pages, result.changed, result.notes) == ({}, (), ())


@pytest.mark.spec049_AC7
def test_a_spec_no_page_names_is_reported() -> None:
    result = mark_built({A: HEADING + _row("X-1", _link("051"), "planned")}, specs=["050"], bugs=())
    assert (result.pages, result.notes) == ({}, (NO_PAGE,))


@pytest.mark.spec049_AC7
@pytest.mark.parametrize(
    ("others", "changes"),
    [
        (_row("X-2", _link("051"), "built"), True),
        (_row("X-2", _link("051"), "built") + _row("X-3", _link("051"), "planned"), False),
        (_row("X-2", _link("051"), "planned"), False),
        ("", False),
    ],
)
def test_a_row_of_two_specs_waits_for_both(others: str, changes: bool) -> None:
    both = f"{_link('050')}, {_link('051')}"
    text = HEADING + _row("X-1", both, "planned") + others
    result = mark_built({A: text}, specs=["050"], bugs=())
    assert result.changed == (("X-1",) if changes else ())
    if not changes:
        [note] = result.notes
        assert "X-1" in note
        assert "spec 051" in note
        assert "by hand" in note


@pytest.mark.spec049_AC7
def test_a_row_of_two_specs_of_the_same_pr_changes() -> None:
    both = f"{_link('050')}, {_link('051')}"
    text = HEADING + _row("X-1", both, "planned")
    assert mark_built({A: text}, specs=["050", "051"], bugs=()).changed == ("X-1",)


# The step -----------------------------------------------------------------------------------------


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project from conftest."""
    return load_project(example_repo)


def _github(*rows: str, files: tuple[str, ...] = ("specs/050-x.md", "src/a.py")) -> FakeGitHub:
    """A PR whose current code passed review and QA, with these rows on a product page."""
    github = FakeGitHub(files=list(files))
    github.contents[A] = HEADING + "".join(rows)
    for step in ("review", "qa"):
        fields = f"project=example role=x step={step} round=1 outcome=ok head={github.head_sha}"
        github.create_comment(7, f"<!-- harness-run v1 {fields} -->")
    return github


def _never(command: list[str], env: dict[str, str]) -> str:
    """Claude must not run."""
    raise AssertionError("Claude was started")


def _step(project: Project, github: FakeGitHub) -> int:
    """Run the page status step."""
    context = PrContext(project, github, APPROVERS, TRUSTED)
    return run_step("page-status", 7, context, ClaudeRun(_never)).code


@pytest.mark.spec049_AC4
@pytest.mark.spec049_AC6
def test_the_step_makes_one_commit_without_claude(project: Project) -> None:
    """The product pages are updated in one commit, and Claude is not used."""
    github = _github(_row("X-1", _link("050"), "planned"), _row("X-2", _link("050"), "planned"))
    github.contents[B] = HEADING + _row("Y-1", _link("050"), "planned")
    head = github.head_sha
    assert _step(project, github) == 0
    [(_, parent, files, message)] = github.commits
    assert parent == head
    assert set(files) == {A, B}
    assert "X-1, X-2, Y-1" in message
    assert "planned |" not in github.contents[A]
    record = [c.body for c in github.comments(7) if "<!-- harness-run " in c.body][-1]
    assert "step=page-status" in record
    assert f"head={head}" in record
    assert "outcome=ok" in record
    assert "No Claude run" in record


@pytest.mark.spec049_AC5
def test_with_nothing_to_change_there_is_no_commit(project: Project) -> None:
    github = _github(_row("X-1", _link("001"), "built"), files=("src/a.py",))
    github.closes = 12
    assert _step(project, github) == 0
    assert github.commits == []
    github.contents[A] = HEADING + _row("X-1", _link("001"), "not yet working (bug #12)")
    assert _step(project, github) == 0
    assert len(github.commits) == 1


@pytest.mark.spec049_AC7
def test_the_owner_is_told_on_the_pr(project: Project) -> None:
    github = _github(_row("X-1", _link("001"), "built"))
    assert _step(project, github) == 0
    assert github.commits == []
    assert NO_PAGE in [c.body for c in github.comments(7)]


@pytest.mark.spec049_AC4
def test_by_hand_the_step_waits_for_a_clean_review_and_qa(project: Project) -> None:
    github = _github(_row("X-1", _link("050"), "planned"))
    save_ledger(
        github, pr=7, ledger=Ledger((replace(finding("Q1", "open"), step="qa"),)), project="example"
    )
    assert _step(project, github) == 1
    github.head_sha = "later"
    assert _step(project, github) == 1
    assert github.commits == []


@pytest.mark.spec049_AC4
def test_a_pr_from_a_fork_is_left_alone(project: Project) -> None:
    github = _github(_row("X-1", _link("050"), "planned"))
    github.head_repo = "someone/example"
    assert _step(project, github) == 1
    assert github.commits == []


@pytest.mark.spec049_AC4
def test_a_refused_commit_says_so_and_is_not_recorded_as_done(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    github = _github(_row("X-1", _link("050"), "planned"))

    def refuse(*_args: object) -> str:
        raise GitHubError("GitHub answered 422", status=422)

    monkeypatch.setattr(github, "commit_files", refuse)
    before = len(github.comments(7))
    assert _step(project, github) == 1
    assert len(github.comments(7)) == before


@pytest.mark.spec049_AC4
@pytest.mark.spec049_AC8
def test_the_status_commit_starts_no_new_review() -> None:
    assert next_move(CHECKED).step == "page-status"
    marked = replace(CHECKED, head="h3", records=[*CHECKED.records, run("page-status", HEAD)])
    assert next_move(marked).ready
    fixed = replace(marked, head="h4", records=[*marked.records, run("fix", "h3")])
    assert next_move(fixed).step == "review"


@pytest.mark.spec049_AC6
def test_no_skill_is_left_for_it() -> None:
    assert not (ROOT / "skills" / "page-status").exists()


@pytest.mark.spec049_AC9
def test_a_review_raises_no_finding_for_a_row_the_harness_will_change() -> None:
    text = " ".join((ROOT / "skills" / "review" / "SKILL.md").read_text(encoding="utf-8").split())
    assert "Raise no finding for a row that still says `planned`" in text


# The GitHub calls ---------------------------------------------------------------------------------


def _client(answers: dict[str, object], seen: list[tuple[str, str, object]]) -> GitHubClient:
    """A client whose requests get these answers, by the last part of their address."""

    def answer(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/repos/acme/example/")
        body = json.loads(request.content) if request.content else None
        seen.append((request.method, path, body))
        return httpx.Response(200, json=answers[path])

    transport = httpx.MockTransport(answer)
    return GitHubClient(token="t", repository="acme/example", transport=transport)


@pytest.mark.spec049_AC4
def test_a_commit_goes_on_top_of_the_branch_and_is_never_forced() -> None:
    seen: list[tuple[str, str, object]] = []
    answers: dict[str, object] = {
        "git/commits/p1": {"tree": {"sha": "t1"}},
        "git/trees": {"sha": "t2"},
        "git/commits": {"sha": "c2"},
        "git/refs/heads/feature/x": {},
    }
    client = _client(answers, seen)
    assert client.commit_files("feature/x", "p1", {A: "new"}, "Say") == "c2"
    entry = {"path": A, "mode": "100644", "type": "blob", "content": "new"}
    assert seen[1:] == [
        ("POST", "git/trees", {"base_tree": "t1", "tree": [entry]}),
        ("POST", "git/commits", {"message": "Say", "tree": "t2", "parents": ["p1"]}),
        ("PATCH", "git/refs/heads/feature/x", {"sha": "c2", "force": False}),
    ]


@pytest.mark.spec049_AC4
def test_a_folder_is_listed_and_a_partial_list_is_refused() -> None:
    tree = [
        {"path": A, "type": "blob"},
        {"path": "docs/product/sub", "type": "tree"},
        {"path": "docs/other.md", "type": "blob"},
    ]
    answers: dict[str, object] = {"git/trees/h1": {"tree": tree, "truncated": False}}
    assert _client(answers, []).folder_files("docs/product/", "h1") == [A]
    answers["git/trees/h1"] = {"tree": tree, "truncated": True}
    with pytest.raises(GitHubError, match="too many files"):
        _client(answers, []).folder_files("docs/product/", "h1")
