"""The team does its GitHub work through harness-github, which allows only what a step needs."""

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.fakes import BOT, FakeGitHub
from vidhi.core.github import Comment, GitHubError
from vidhi.core.team_github import TEAM_LABELS, read_refusal, search_refusal
from vidhi.services import team_github

REPO = "acme/shop"


@pytest.mark.parametrize(
    "path",
    [
        "issues/7",
        "issues/7/comments",
        "issues/comments/123",
        "pulls/7",
        "pulls/7/comments",
        "pulls/7/files",
        "pulls/7/reviews",
        "commits/0f3a9c1/check-runs",
        "commits/0f3a9c1",
        f"repos/{REPO}/issues/7",
        f"/repos/{REPO}/pulls/7",
    ],
)
def test_what_a_step_reads_is_allowed(path: str) -> None:
    """Issues, pull requests, commits and checks of the project's repository can be read."""
    assert read_refusal(path, REPO) == ""


@pytest.mark.parametrize(
    "path",
    [
        "repos/other/repo/issues/7",
        "actions/secrets",
        "actions/variables",
        "collaborators",
        "issues/7/../../collaborators",
        "issues/7?x=1",
        "issues/7#x",
        "issues/%2e%2e/secrets",
        "commits/main/../../keys",
        "hooks",
        "keys",
        "",
        "../user",
        "https://api.github.com/user",
    ],
)
def test_nothing_else_can_be_read(path: str) -> None:
    """Another repository, settings, secrets or a path that climbs out is refused."""
    assert read_refusal(path, REPO) != ""


@pytest.mark.parametrize("words", ["login fails", "is:open label:bug crash", '"exact words"'])
def test_a_search_of_the_repository_is_allowed(words: str) -> None:
    """Plain words and ordinary filters are allowed."""
    assert search_refusal(words) == ""


@pytest.mark.parametrize(
    "words", ["repo:other/x a", "a ORG:other", "user:someone", "-repo:acme/shop a", '"repo:x"', ""]
)
def test_a_search_cannot_look_elsewhere(words: str) -> None:
    """A search may not name a repository, an organisation or a user."""
    assert search_refusal(words) != ""


def test_the_team_may_add_only_its_own_labels() -> None:
    """No label that starts, steers or approves work is one the team may set."""
    assert {
        "owner:ai",
        "ai:spec-review",
        "ai:needs-human",
        "ai:needs-spec",
        "bug",
        "feature",
    } == set(TEAM_LABELS)


@pytest.mark.parametrize(
    "label", ["ready", "ai:pipeline", "ai:ready-to-merge", "screens", "interview", "Ready", "x"]
)
def test_another_label_is_refused_both_ways(label: str) -> None:
    """The label is neither added nor taken off."""
    github = Pulls(labels=["screens", "x"])

    added = team_github.label(github, 7, label, remove=False)
    removed = team_github.label(github, 7, label, remove=True)

    assert (added.code, removed.code) == (1, 1)
    assert github.labels == ["screens", "x"]


def test_a_team_label_is_added_and_removed() -> None:
    """The labels a step uses work."""
    github = Pulls(labels=[])

    assert team_github.label(github, 7, "ai:spec-review", remove=False).code == 0
    assert github.labels == ["ai:spec-review"]
    assert team_github.label(github, 7, "ai:spec-review", remove=True).code == 0
    assert github.labels == []


def test_a_comment_is_posted() -> None:
    """The text is posted on the issue or pull request."""
    github = Pulls()

    outcome = team_github.comment(github, 7, "hello\n")

    assert outcome.code == 0
    assert github.stored[-1].body == "hello\n"


@pytest.mark.parametrize("text", ["", "  \n"])
def test_an_empty_comment_is_refused(text: str) -> None:
    """Nothing to say is a mistake, not a comment."""
    github = Pulls()

    assert team_github.comment(github, 7, text).code == 1
    assert github.stored == []


def test_the_teams_own_comment_can_be_edited() -> None:
    """A comment the team wrote can be changed."""
    github = Pulls(stored=[Comment(id=4, body="old", author=BOT)])

    assert team_github.edit_comment(github, 4, "new", own=BOT).code == 0
    assert github.stored[0].body == "new"


@pytest.mark.parametrize(
    ("author", "body"),
    [
        ("someone", "old"),
        (BOT, "<!-- harness-ledger v1 project=x -->\n[]"),
        (BOT, "Run record: engineer\n<!-- harness-run v1 project=x role=a -->"),
        (BOT, "Plan approved: yes.\n<!--harness-plan-pin v1 project=x plan=1 approval=2 -->"),
        (BOT, "/approve-spec"),
    ],
)
def test_another_comment_cannot_be_edited(author: str, body: str) -> None:
    """A person's comment and the harness's own records stay as they are."""
    github = Pulls(stored=[Comment(id=4, body=body, author=author)])

    assert team_github.edit_comment(github, 4, "new", own=BOT).code == 1
    assert github.stored[0].body == body


class Pulls(FakeGitHub):
    """A GitHub that also opens and describes pull requests."""

    repository = REPO
    default = "trunk"
    opened: tuple[str, str, str, str] | None = None
    described: tuple[int, str] | None = None

    def create_pull(self, title: str, body: str, head: str, base: str) -> int:
        """Note a draft pull request and give its number."""
        self.opened = (title, body, head, base)
        return 12

    def default_branch(self) -> str:
        """The name of the default branch."""
        return self.default

    def get(self, path: str, params: dict[str, str] | None = None) -> Any:
        """Nothing to read, unless a test says otherwise."""
        return {"items": []}

    def pages(self, path: str, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
        """An empty list, unless a test says otherwise."""
        return []

    def diff(self, path: str) -> str:
        """No changes, unless a test says otherwise."""
        return ""

    inline: tuple[int, str, int, str] | None = None

    def create_review_comment(self, number: int, path: str, line: int, body: str) -> None:
        """Note a comment on a line."""
        self.inline = (number, path, line, body)

    def edit_pull(self, number: int, body: str) -> None:
        """Note the new description."""
        self.described = (number, body)


def _git(folder: Path, *words: str) -> str:
    """Run git in a folder."""
    command = ["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t", *words]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """A copy of a repository with a default branch called trunk, on a branch of its own."""
    origin, copy = tmp_path / "acme" / "shop.git", tmp_path / "copy"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "trunk", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(copy)], check=True, capture_output=True)
    _git(copy, "checkout", "-q", "-b", "trunk")
    _git(copy, "commit", "-q", "--allow-empty", "-m", "start")
    _git(copy, "push", "-q", "origin", "trunk")
    _git(copy, "checkout", "-q", "-b", "spec-1")
    _git(copy, "commit", "-q", "--allow-empty", "-m", "work")
    return copy


def _branches(checkout: Path) -> dict[str, str]:
    """The branches of the origin, with their commits."""
    listed = _git(checkout, "ls-remote", "--heads", "origin").splitlines()
    return {line.split("refs/heads/")[1]: line.split()[0] for line in listed}


def test_the_branch_is_pushed_and_nothing_else(checkout: Path) -> None:
    """The step's branch arrives with its commit; no tag and no other branch goes with it."""
    _git(checkout, "branch", "other")
    _git(checkout, "tag", "-a", "v9", "-m", "tag")
    _git(checkout, "config", "push.followTags", "true")
    before = _branches(checkout)

    assert team_github.push(Pulls(), checkout).code == 0
    assert _branches(checkout) == before | {"spec-1": _git(checkout, "rev-parse", "HEAD")}
    assert _git(checkout, "ls-remote", "--tags", "origin") == ""


@pytest.mark.parametrize("branch", ["trunk", "main", "master"])
def test_the_default_branch_is_never_pushed(checkout: Path, branch: str) -> None:
    """Whatever it is called, nothing is pushed to it, nor to main or master."""
    before = _branches(checkout)
    _git(checkout, "checkout", "-q", "-B", branch)
    _git(checkout, "commit", "-q", "--allow-empty", "-m", "more")

    outcome = team_github.push(Pulls(), checkout)

    assert outcome.code == 1
    assert _branches(checkout) == before


def test_a_push_never_forces(checkout: Path) -> None:
    """A branch that moved in the meantime is refused, not overwritten."""
    team_github.push(Pulls(), checkout)
    there = _git(checkout, "rev-parse", "HEAD")
    _git(checkout, "reset", "-q", "--hard", "HEAD~1")
    _git(checkout, "commit", "-q", "--allow-empty", "-m", "other")

    outcome = team_github.push(Pulls(), checkout)

    assert outcome.code == 1
    assert _branches(checkout)["spec-1"] == there


@pytest.mark.parametrize("default", ["", "spec-1"])
def test_nothing_is_pushed_unless_the_default_branch_is_known_to_be_another(
    checkout: Path, default: str
) -> None:
    """GitHub says which branch is the default, whatever the local settings say."""
    github = Pulls()
    github.default = default
    before = _branches(checkout)

    assert team_github.push(github, checkout).code == 1
    assert _branches(checkout) == before


def test_nothing_is_pushed_to_another_repository(checkout: Path, tmp_path: Path) -> None:
    """A push address changed to point elsewhere is refused."""
    elsewhere = tmp_path / "decoy.git"
    subprocess.run(["git", "init", "-q", "--bare", str(elsewhere)], check=True)
    _git(checkout, "config", "remote.origin.pushurl", str(elsewhere))

    assert team_github.push(Pulls(), checkout).code == 1
    assert _git(checkout, "ls-remote", "--heads", str(elsewhere)) == ""


def test_no_branch_means_no_push(checkout: Path) -> None:
    """A commit that is on no branch is not pushed."""
    _git(checkout, "checkout", "-q", "--detach")

    assert team_github.push(Pulls(), checkout).code == 1


def test_a_draft_pull_request_is_opened_with_its_labels(checkout: Path) -> None:
    """It goes from the current branch to the default branch."""
    github = Pulls(labels=[])
    team_github.push(Pulls(), checkout)

    outcome = team_github.open_pull(
        github, checkout, "Spec 1", "Closes #7\n", ["owner:ai", "ai:spec-review"]
    )

    assert outcome.code == 0
    assert github.opened == ("Spec 1", "Closes #7\n", "spec-1", "trunk")
    assert github.labels == ["owner:ai", "ai:spec-review"]
    assert "12" in outcome.lines[0].text


@pytest.mark.parametrize("branch", ["trunk", ""])
def test_no_pull_request_from_the_default_branch_or_no_branch(checkout: Path, branch: str) -> None:
    """There must be a branch with the work."""
    _git(checkout, "checkout", "-q", *([branch] if branch else ["--detach"]))
    github = Pulls()

    assert team_github.open_pull(github, checkout, "t", "b", []).code == 1
    assert github.opened is None


def test_no_pull_request_with_a_label_the_team_may_not_set(checkout: Path) -> None:
    """Nothing is opened when one of the labels is refused."""
    github = Pulls(labels=[])

    outcome = team_github.open_pull(github, checkout, "t", "b", ["ai:pipeline"])

    assert outcome.code == 1
    assert github.opened is None


def test_the_description_of_the_branchs_own_pull_request_is_replaced(checkout: Path) -> None:
    """The pull request's text is the new one."""
    github = Pulls(head_ref="spec-1", head_repo=REPO)

    assert team_github.describe(github, checkout, 7, "new text").code == 0
    assert github.described == (7, "new text")


@pytest.mark.parametrize(("head", "repo"), [("other", REPO), ("spec-1", "fork/shop")])
def test_another_pull_requests_description_stays(checkout: Path, head: str, repo: str) -> None:
    """Only the pull request of the checked-out branch can be changed."""
    github = Pulls(head_ref=head, head_repo=repo)

    assert team_github.describe(github, checkout, 7, "new text").code == 1
    assert github.described is None


def test_a_refusal_of_github_is_told(checkout: Path) -> None:
    """What GitHub will not do is reported, not hidden."""

    class Refusing(Pulls):
        def create_pull(self, title: str, body: str, head: str, base: str) -> int:
            """Refuse."""
            raise GitHubError("GitHub answered 422")

    with pytest.raises(GitHubError):
        team_github.open_pull(Refusing(), checkout, "t", "b", [])


class Reading(Pulls):
    """A GitHub that notes what is asked of it."""

    asked: tuple[str, str] | None = None
    repository = REPO

    def get(self, path: str, params: dict[str, str] | None = None) -> Any:
        """One thing."""
        self.asked = ("get", path if params is None else f"{path} {params['q']}")
        return {"number": 7, "items": []}

    def pages(self, path: str, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
        """A list."""
        self.asked = ("pages", path)
        return [{"body": "a"}]

    def diff(self, path: str) -> str:
        """The changes."""
        self.asked = ("diff", path)
        return "+line"


@pytest.mark.parametrize(
    ("path", "diff", "asked"),
    [
        ("issues/7", False, ("get", f"/repos/{REPO}/issues/7")),
        (f"repos/{REPO}/issues/7/comments", False, ("pages", f"/repos/{REPO}/issues/7/comments")),
        ("pulls/7/files", False, ("pages", f"/repos/{REPO}/pulls/7/files")),
        ("issues/comments/5", False, ("get", f"/repos/{REPO}/issues/comments/5")),
        ("pulls/7", True, ("diff", f"/repos/{REPO}/pulls/7")),
    ],
)
def test_reading_asks_the_right_thing(path: str, diff: bool, asked: tuple[str, str]) -> None:
    """Lists come whole, one thing comes alone, and changes come as text."""
    github = Reading()

    outcome = team_github.read(github, path, diff=diff)

    assert (outcome.code, github.asked) == (0, asked)


def test_a_refused_read_asks_nothing() -> None:
    """GitHub is not called at all."""
    github = Reading()

    assert team_github.read(github, "actions/secrets").code == 1
    assert github.asked is None


def test_a_search_stays_in_the_repository() -> None:
    """The repository is always named by the harness."""
    github = Reading()

    assert team_github.search(github, "crash").code == 0
    assert github.asked == ("get", f"/search/issues repo:{REPO} crash")


SKILLS = Path(__file__).parent.parent / "skills"
# The skills whose step reads or writes on GitHub. /vidhi:run only starts other steps, and
# /vidhi:init is the owner's own setup, not a team step.
ON_GITHUB = sorted(
    path.parent.name
    for path in SKILLS.glob("*/SKILL.md")
    if path.parent.name not in ("run", "init")
)
HOW = 'uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-github'


@pytest.mark.parametrize("skill", ON_GITHUB)
def test_each_step_is_told_to_use_the_command(skill: str) -> None:
    """The team does not reach for gh or git push on its own."""
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")

    assert HOW in text
    assert "never with `gh` or `git push`" in " ".join(text.split())
    assert "gh api" not in text
    assert "gh issue" not in text or "never with `gh issue comment`" in text


RECORDS = [
    "<!-- harness-ledger v1 project=x -->",
    "text\n<!-- harness-run v1 project=x role=r step=s round=1 outcome=ok -->",
    "<!--harness-spec-pin v1 project=x approval=1 head=a specs=b -->",
    "<!-- harness-interview-draft v1 project=x -->",
    "<!-- harness-command v1 project=x comment=1 -->",
    "/approve-spec",
    "please run /approve-spec now",
]


@pytest.mark.parametrize("text", RECORDS)
def test_the_team_cannot_write_a_record_or_a_command(checkout: Path, text: str) -> None:
    """Not in a comment, an edit, an inline comment or a pull request's text."""
    github = Pulls(
        head_ref="spec-1", head_repo=REPO, stored=[Comment(id=4, body="old", author=BOT)]
    )

    codes = [
        team_github.comment(github, 7, text).code,
        team_github.edit_comment(github, 4, text, own=BOT).code,
        team_github.review_comment(github, 7, "a.py", 3, text).code,
        team_github.describe(github, checkout, 7, text).code,
        team_github.open_pull(github, checkout, "t", text, []).code,
        team_github.open_pull(github, checkout, text, "b", []).code,
    ]

    assert codes == [1] * 6
    assert [c.body for c in github.stored] == ["old"]
    assert (github.opened, github.described, github.inline) == (None, None, None)


@pytest.mark.parametrize(
    "kind",
    [
        "review",
        "qa",
        "spec-review",
        "test-review",
        "bug-check",
        "design",
        "walkthrough",
        "accepted-risk",
        "questions",
    ],
)
def test_the_teams_own_markers_are_posted(kind: str) -> None:
    """The lines the steps are told to end their comments with."""
    body = f"Summary\n<!-- harness-{kind} v1 project=x step=issue count=2 -->"

    assert team_github.comment(Pulls(), 7, body).code == 0


def test_a_comment_is_not_edited_without_the_agent_app() -> None:
    """Signed in as a person, the team cannot tell its comments from theirs."""
    github = Pulls(stored=[Comment(id=4, body="old", author="owner")])

    assert team_github.edit_comment(github, 4, "new", own="owner").code == 1
    assert github.stored[0].body == "old"


def test_an_inline_comment_is_put_on_a_line() -> None:
    """A review can point at the line it means."""
    github = Pulls()

    assert team_github.review_comment(github, 7, "src/a.py", 3, "why?").code == 0
    assert github.inline == (7, "src/a.py", 3, "why?")


@pytest.mark.parametrize("name", ["ai:needs-human", "ai:needs-spec"])
def test_a_hold_is_not_taken_off_by_the_team(name: str) -> None:
    """Only the owner releases what waits for them."""
    github = Pulls(labels=[name])

    assert team_github.label(github, 7, name, remove=True).code == 1
    assert github.labels == [name]


@pytest.mark.parametrize("words", ["a OR is:issue", "x) OR (is:pr", "a or b OR c", "(a)"])
def test_a_search_cannot_widen_itself(words: str) -> None:
    """No alternatives or groups, which could get around the repository."""
    assert search_refusal(words) != ""


def test_results_from_another_repository_are_left_out() -> None:
    """Whatever the words did, only this repository's results are shown."""
    mine = {"number": 1, "repository_url": f"https://api.github.com/repos/{REPO}"}
    theirs = {"number": 2, "repository_url": "https://api.github.com/repos/other/repo"}

    class Both(Pulls):
        def get(self, path: str, params: dict[str, str] | None = None) -> Any:
            """Results from two places."""
            return {"total_count": 2, "items": [mine, theirs]}

    outcome = team_github.search(Both(), "crash")

    assert json.loads(outcome.lines[0].text) == [mine]


def test_every_check_is_read() -> None:
    """More checks than one answer holds are all shown."""

    class Many(Reading):
        def get(self, path: str, params: dict[str, str] | None = None) -> Any:
            """One hundred checks, then three."""
            count = 100 if (params or {}).get("page") == "1" else 3
            return {"total_count": 103, "check_runs": [{"name": "c"}] * count}

    outcome = team_github.read(Many(), "commits/0f3a9c1/check-runs")

    assert len(json.loads(outcome.lines[0].text)["check_runs"]) == 103


@pytest.mark.parametrize("path", ["pulls/7/commits", "issues/7/events", "milestones", "labels"])
def test_the_lists_a_step_needs_can_be_read(path: str) -> None:
    """A pull request's commits, an issue's label history, milestones and labels."""
    github = Reading()

    assert team_github.read(github, path).code == 0
    assert github.asked == ("pages", f"/repos/{REPO}/{path}")


def test_a_pull_request_opened_but_not_labelled_still_gives_its_number(checkout: Path) -> None:
    """The number is not lost when the labels fail."""

    class NoLabels(Pulls):
        def add_labels(self, pr: int, labels: list[str]) -> None:
            """Refuse."""
            raise GitHubError("GitHub answered 500")

    outcome = team_github.open_pull(NoLabels(), checkout, "t", "b", ["owner:ai"])

    assert outcome.code == 1
    assert "#12" in outcome.lines[0].text


def test_the_repositorys_name_is_compared_without_regard_to_capitals(checkout: Path) -> None:
    """GitHub may write the name with other capitals than the settings do."""
    github = Pulls(head_ref="spec-1", head_repo="Acme/Shop")

    assert team_github.describe(github, checkout, 7, "new text").code == 0


@pytest.mark.parametrize("step", ["spec", "plan"])
def test_only_the_issue_steps_question_count_is_the_teams(step: str) -> None:
    """The counts of the other steps are the harness's."""
    body = f"<!-- harness-questions v1 project=x step={step} count=0 -->"

    assert team_github.comment(Pulls(), 7, body).code == 1


def test_a_refused_command_word_is_named() -> None:
    """The team is told which words to change."""
    outcome = team_github.comment(Pulls(), 7, "then run /defer R1 later")

    assert "/defer" in outcome.lines[0].text


def test_a_description_outside_a_repository_is_refused(tmp_path: Path) -> None:
    """A folder with no branch gives a reason, not a crash."""
    github = Pulls(head_ref="spec-1", head_repo=REPO)

    assert team_github.describe(github, tmp_path, 7, "new text").code == 1
