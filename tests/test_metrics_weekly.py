"""The weekly metrics run: a start date, both files from one read, publishing them to a branch of
their own and the run's summary. Git runs against a local bare repository and GitHub is faked, so
nothing reaches the network."""

from datetime import date
from pathlib import Path

import httpx
import pytest

from tests.conftest import git, write_settings
from tests.test_metricsource import handler
from vidhi.adapters.github_rest import GitHubClient
from vidhi.adapters.metrics_source import GitHubMetricsSource
from vidhi.core.github import GitHubError
from vidhi.core.outcome import Outcome
from vidhi.core.pr_record import PrRecord
from vidhi.core.project import load_project
from vidhi.services.metrics_weekly import run_weekly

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
        publish=publish,
        summary=summary,
        today=TODAY,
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
