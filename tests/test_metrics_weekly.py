"""The weekly metrics run: a start date, both files from one read, publishing them to a branch of
their own and the run's summary. Git runs against a local bare repository and GitHub is faked, so
nothing reaches the network."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import httpx
import pytest

from tests.conftest import git, write_settings
from tests.test_metricsource import handler
from vidhi.adapters.git import run_git
from vidhi.adapters.github_rest import GitHubClient
from vidhi.adapters.metrics_source import GitHubMetricsSource
from vidhi.core.github import Comment, GitHubError
from vidhi.core.ledger import Ledger
from vidhi.core.outcome import Outcome
from vidhi.core.pr_record import PrRecord
from vidhi.core.project import load_project
from vidhi.services.metrics_weekly import Delivery, run_weekly

BRANCH = "vidhi-metrics"
TODAY = date(2026, 12, 16)


def record(number: int, *, labels: tuple[str, ...] = ("owner:ai",)) -> PrRecord:
    """A merged PR with nothing on it but its number and labels."""
    return PrRecord(
        number=number,
        title=f"PR {number}",
        state="merged",
        labels=labels,
        created_at="2026-12-01T10:00:00Z",
        merged_at="2026-12-01T12:00:00Z",
        additions=1,
        deletions=1,
        comments=(),
        commit_dates=(),
        first_commit_checks=(),
        spec_text=None,
    )


class Source:
    """A metrics source with fixed PRs that counts how often they are read, or fails."""

    def __init__(self, *prs: PrRecord, error: str = "") -> None:
        """Serve prs, or raise GitHubError with error when one is given."""
        self.prs, self.error, self.reads = list(prs), error, 0

    def metric_prs(self) -> list[PrRecord]:
        """The PRs, counting the read."""
        self.reads += 1
        if self.error:
            raise GitHubError(self.error)
        return self.prs

    def escaped_defect_bodies(self) -> list[str]:
        """No escaped defects."""
        return []


@pytest.fixture
def project_repo(tmp_path: Path) -> Path:
    """A clone of a local bare repository, holding the example settings on main."""
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    origin.mkdir()
    git(origin, "init", "-q", "--bare", "-b", "main")
    work.mkdir()
    git(work, "init", "-q", "-b", "main")
    git(work, "config", "user.email", "test@example.invalid")
    git(work, "config", "user.name", "Test")
    git(work, "config", "commit.gpgsign", "false")
    write_settings(work)
    git(work, "add", "-A")
    git(work, "commit", "-qm", "settings")
    git(work, "remote", "add", "origin", str(origin))
    git(work, "push", "-q", "origin", "main")
    return work


def run(
    repo: Path, source: Source, *, publish: str | None = BRANCH, summary: Path | None = None
) -> Outcome:
    """One weekly run of the example project in repo."""
    return run_weekly(
        source,
        project=load_project(repo),
        approvers=frozenset({"the-owner"}),
        trusted=frozenset({"the-owner"}),
        delivery=Delivery(publish, summary, TODAY),
    )


def on_branch(repo: Path, *args: str) -> str:
    """Run a git command in the bare origin, where the published branch lives."""
    return git(repo.parent / "origin.git", *args)


def commits(repo: Path) -> int:
    """How many commits the metrics branch has."""
    return int(on_branch(repo, "rev-list", "--count", BRANCH))


@pytest.mark.spec010_AC2
def test_c1_a_start_date_leaves_out_older_prs_before_reading_them() -> None:
    """PRs opened before the date are dropped with no request made for them."""
    asked: list[str] = []

    def counting(request: httpx.Request) -> httpx.Response:
        """The fake GitHub, noting each path asked for."""
        asked.append(request.url.path)
        return handler(request)

    client = GitHubClient(
        token="t", repository="acme/example", transport=httpx.MockTransport(counting)
    )
    assert GitHubMetricsSource(client, since=date(2026, 12, 2)).metric_prs() == []
    assert asked == ["/repos/acme/example/pulls"]
    on_the_day = GitHubMetricsSource(client, since=date(2026, 12, 1)).metric_prs()
    assert [pr.number for pr in on_the_day] == [1, 2]


@pytest.mark.spec010_AC9
def test_c1_a_period_with_no_prs_gives_empty_files_and_says_so(project_repo: Path) -> None:
    """A header-only CSV, an empty export and a message."""
    outcome = run(project_repo, Source(), publish=None)
    folder = project_repo / ".harness" / "metrics"
    assert outcome.code == 0
    assert "No pull requests found." in outcome.stdout
    assert len((folder / "prs.csv").read_text("utf-8").splitlines()) == 1
    assert (folder / "export.jsonl").read_text("utf-8") == ""


@pytest.mark.spec010_AC3
def test_c2_both_files_come_from_one_read(project_repo: Path) -> None:
    """The metrics file and the export are written from a single read of the PRs."""
    source = Source(record(1))
    outcome = run(project_repo, source, publish=None)
    assert outcome.code == 0
    assert source.reads == 1
    assert (project_repo / ".harness" / "metrics" / "export.jsonl").is_file()


@pytest.mark.spec010_AC4
def test_c3_publishing_creates_a_branch_with_only_the_two_files(project_repo: Path) -> None:
    """The first run makes a branch with no parent; the working tree is left as it was."""
    head = git(project_repo, "rev-parse", "HEAD")
    assert run(project_repo, Source(record(1))).code == 0
    assert on_branch(project_repo, "ls-tree", "--name-only", BRANCH).splitlines() == [
        "export.jsonl",
        "prs.csv",
    ]
    assert commits(project_repo) == 1
    message = on_branch(project_repo, "log", "-1", "--format=%an|%s", BRANCH)
    assert message == "github-actions[bot]|Metrics 2026-12-16: 1 PR"
    assert git(project_repo, "rev-parse", "HEAD") == head
    assert git(project_repo, "branch", "--show-current") == "main"
    assert git(project_repo, "diff", "--cached", "--name-only") == ""


@pytest.mark.spec010_AC4
def test_c3_another_author_in_the_environment_is_not_used(
    project_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The commit is the bot's, also where git is told to use someone else's name."""
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "someone")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "someone@example.invalid")
    assert run(project_repo, Source(record(1))).code == 0
    names = on_branch(project_repo, "log", "-1", "--format=%an|%cn|%ae|%ce", BRANCH)
    bot = "github-actions[bot]"
    address = f"41898282+{bot}@users.noreply.github.com"
    assert names == f"{bot}|{bot}|{address}|{address}"


@pytest.mark.spec010_AC4
def test_c3_a_changed_run_adds_one_commit_on_top(project_repo: Path) -> None:
    """Earlier files stay readable in the history."""
    run(project_repo, Source(record(1)))
    run(project_repo, Source(record(1), record(2)))
    assert commits(project_repo) == 2
    assert len(on_branch(project_repo, "show", f"{BRANCH}~1:prs.csv").splitlines()) == 2
    assert len(on_branch(project_repo, "show", f"{BRANCH}:prs.csv").splitlines()) == 3


@pytest.mark.spec010_AC6
def test_c4_an_unchanged_run_adds_no_commit(project_repo: Path) -> None:
    """The same files again change nothing on the branch."""
    run(project_repo, Source(record(1)))
    outcome = run(project_repo, Source(record(1)))
    assert outcome.code == 0
    assert commits(project_repo) == 1
    assert "no commit" in outcome.stdout


@pytest.mark.spec010_AC7
def test_c5_the_summary_names_the_pr_count(project_repo: Path, tmp_path: Path) -> None:
    """The summary is appended to the file the workflow gives."""
    summary = tmp_path / "summary.md"
    summary.write_text("before\n", "utf-8")
    run(project_repo, Source(record(1), record(2)), summary=summary)
    text = summary.read_text("utf-8")
    assert text.startswith("before\n")
    assert "Wrote 2 rows" in text
    assert "No finding kind on 3 or more PRs." in text


@pytest.mark.spec010_AC8
@pytest.mark.parametrize(
    ("source", "reason"),
    [
        (Source(error="GitHub rate limit reached"), "rate limit"),
        (Source(record(1, labels=("owner:ai", "owner:human"))), "both owner:ai and owner:human"),
    ],
)
def test_c6_a_failed_run_leaves_the_branch_and_says_why(
    project_repo: Path, tmp_path: Path, source: Source, reason: str
) -> None:
    """Nothing is published and the reason reaches the summary."""
    run(project_repo, Source(record(1)))
    before = on_branch(project_repo, "rev-parse", BRANCH)
    summary = tmp_path / "summary.md"
    outcome = run(project_repo, source, summary=summary)
    assert outcome.code == 1
    assert on_branch(project_repo, "rev-parse", BRANCH) == before
    assert reason in summary.read_text("utf-8")


@pytest.mark.spec010_AC8
def test_c7_a_rejected_push_fails_the_run_and_is_not_forced(project_repo: Path) -> None:
    """When the server refuses the push the run fails and says so."""
    hook = project_repo.parent / "origin.git" / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'refused by a rule' >&2\nexit 1\n", "utf-8", newline="\n")
    hook.chmod(0o755)
    outcome = run(project_repo, Source(record(1)))
    assert outcome.code == 1
    assert "refused by a rule" in outcome.stderr
    assert on_branch(project_repo, "branch", "--list", BRANCH) == ""


@pytest.mark.spec010_AC3
@pytest.mark.parametrize(
    "options",
    [["--since", "last week"], ["--since", "2026-12-01", "--publish", BRANCH]],
)
def test_the_command_refuses_a_bad_date_and_publishing_a_partial_period(
    monkeypatch: pytest.MonkeyPatch, options: list[str]
) -> None:
    """Both stop with code 2 before anything is read."""
    from vidhi.cli.metrics import main

    monkeypatch.setattr("sys.argv", ["harness-metrics", *options])
    with pytest.raises(SystemExit) as stopped:
        main()
    assert stopped.value.code == 2


def add_branch(repo: Path, branch: str) -> None:
    """Push the clone's main, which holds other files, to another branch of origin."""
    git(repo, "push", "-q", "origin", f"main:refs/heads/{branch}")


@pytest.mark.spec010_AC4
@pytest.mark.parametrize("branch", ["main", "feature/work"])
def test_publishing_refuses_a_branch_that_holds_other_files(
    project_repo: Path, branch: str
) -> None:
    """The default branch and any branch with other files are left as they are."""
    if branch != "main":
        add_branch(project_repo, branch)
    before = on_branch(project_repo, "rev-parse", branch)
    outcome = run(project_repo, Source(record(1)), publish=branch)
    assert outcome.code == 1
    assert on_branch(project_repo, "rev-parse", branch) == before


@pytest.mark.spec010_AC4
def test_publishing_refuses_the_default_branch_even_with_only_the_two_files(
    project_repo: Path,
) -> None:
    """The default branch is never published to, whatever it holds."""
    run(project_repo, Source(record(1)))
    on_branch(project_repo, "symbolic-ref", "HEAD", f"refs/heads/{BRANCH}")
    outcome = run(project_repo, Source(record(1), record(2)))
    assert outcome.code == 1
    assert "default branch" in outcome.stderr
    assert commits(project_repo) == 1


@pytest.mark.spec010_AC4
def test_a_branch_whose_name_ends_the_same_is_not_mistaken_for_it(project_repo: Path) -> None:
    """Only the exact branch name counts."""
    add_branch(project_repo, f"x/refs/heads/{BRANCH}")
    assert run(project_repo, Source(record(1))).code == 0
    assert commits(project_repo) == 1


@pytest.mark.spec010_AC8
def test_c7_a_branch_that_moved_is_not_overwritten(
    project_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Someone else's commit, made between the read and the push, survives and the run fails."""
    run(project_repo, Source(record(1)))
    other: list[str] = []

    def moving(repo: Path, *args: str, **options: dict[str, str]) -> str:
        """Git as usual, but the branch gains a commit on origin just before the push."""
        if args[0] == "push":
            tree = on_branch(project_repo, "rev-parse", f"{BRANCH}^{{tree}}")
            identity = ("-c", "user.name=Other", "-c", "user.email=other@example.invalid")
            commit = (*identity, "commit-tree", tree, "-p", BRANCH, "-m", "other")
            other.append(on_branch(project_repo, *commit))
            on_branch(project_repo, "update-ref", f"refs/heads/{BRANCH}", other[0])
        return run_git(repo, *args, **options)

    monkeypatch.setattr("vidhi.adapters.git_branch.run_git", moving)
    outcome = run(project_repo, Source(record(1), record(2)))
    assert outcome.code == 1
    assert on_branch(project_repo, "rev-parse", BRANCH) == other[0]


@pytest.mark.spec010_AC7
def test_c5_the_summary_lists_the_repeated_finding_kinds(
    project_repo: Path, tmp_path: Path
) -> None:
    """A rule cited on three PRs is named in the summary file, with the PRs."""
    finding = {
        "id": "R1",
        "step": "review",
        "round": 1,
        "blocking": True,
        "confidence": "high",
        "rule": "B7",
        "file": None,
        "line_start": None,
        "line_end": None,
        "evidence": "seen",
    }
    body = Ledger().add_dict(finding).to_comment("example")
    ledger = Comment(id=1, body=body, author="the-owner")
    prs = [replace(record(number), comments=(ledger,)) for number in (1, 2, 3)]
    summary = tmp_path / "summary.md"
    assert run(project_repo, Source(*prs), summary=summary).code == 0
    assert "B7: 3 PRs (#1, #2, #3)" in summary.read_text("utf-8")


@pytest.mark.spec010_AC3
def test_the_published_files_have_unix_line_endings(project_repo: Path) -> None:
    """The same data publishes the same bytes from any computer."""
    run(project_repo, Source(record(1), record(2)))
    folder = project_repo / ".harness" / "metrics"
    assert b"\r" not in (folder / "prs.csv").read_bytes()
    exported = Comment(id=1, body="", author="the-owner")
    run(project_repo, Source(replace(record(3), comments=(exported,))))
    assert b"\r" not in (folder / "export.jsonl").read_bytes()


@pytest.mark.spec010_AC8
@pytest.mark.parametrize(
    ("missing", "reason"), [("GITHUB_TOKEN", "GITHUB_TOKEN"), ("HARNESS_OWNER", "HARNESS_OWNER")]
)
def test_c6_a_setup_failure_reaches_the_summary(
    example_repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    missing: str,
    reason: str,
) -> None:
    """A run that cannot start says why on its page too."""
    from vidhi.cli.metrics import main

    summary = tmp_path / "summary.md"
    monkeypatch.chdir(example_repo)
    for name, value in (("HARNESS_OWNER", "the-owner"), ("GITHUB_TOKEN", "t")):
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("VIDHI_AGENT_SLUG", "acme-team")
    monkeypatch.delenv(missing)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.setattr("sys.argv", ["harness-metrics", "--export", "--summary", str(summary)])
    with pytest.raises(SystemExit) as stopped:
        main()
    assert stopped.value.code == 2
    assert reason in summary.read_text("utf-8")
