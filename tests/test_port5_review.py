"""Edge cases from the independent review of port PR 5 (metrics and export). Each test names
its finding (B1 to B3, N)."""

import json
from pathlib import Path

import pytest

from tests.fakes import BOT, FakeSource
from vidhi.core.github import Comment
from vidhi.core.ledger import Finding, LedgerError
from vidhi.core.markers import read_markers
from vidhi.core.project import load_project
from vidhi.services.export import judgements, run_export
from vidhi.services.metrics import run_metrics

TRUSTED = frozenset({BOT, "github-actions[bot]", "the-owner"})
RECORD = (
    "<!-- harness-run v1 project=example role=engineer step=implement round=1 outcome=ok "
    "turns={turns} -->"
)


# B1: a number written with non-ASCII digits is malformed, not a crash.
@pytest.mark.AC45
def test_b1_unicode_digits_make_a_record_malformed_not_a_crash() -> None:
    """A number written with "²" is not a number: the record does not read."""
    text = RECORD.format(turns="²")
    assert read_markers(text, kind="run", project="example") == []


@pytest.mark.AC45
def test_b1_the_export_skips_and_counts_such_a_record(example_repo: Path) -> None:
    """A record with "turns=²" from a trusted account is counted as malformed."""
    source = FakeSource()
    source.comment(12, RECORD.format(turns="²"))
    out = example_repo / "export.jsonl"
    outcome = run_export(
        source,
        project=load_project(example_repo),
        approvers=frozenset({"the-owner"}),
        trusted=TRUSTED,
        out=out,
    )
    assert outcome.code == 0
    assert "Skipped 1 malformed record." in outcome.stdout


def _finding(**changes: object) -> dict[str, object]:
    """A ledger entry as JSON, with the given fields changed."""
    data: dict[str, object] = {
        "id": "R1",
        "step": "review",
        "round": 1,
        "blocking": True,
        "confidence": "high",
        "rule": "B1",
        "file": None,
        "line_start": None,
        "line_end": None,
        "evidence": "seen",
    }
    data.update(changes)
    return data


# B2: a finding's history must be a path the ledger allows.
@pytest.mark.AC22
@pytest.mark.parametrize(
    ("history", "status"),
    [
        (["open"], "upheld"),
        (["open", "accepted"], "dismissed"),
        (["anything"], "resolved"),
        (["disputed"], "upheld"),
    ],
)
def test_b2_an_impossible_history_is_refused(history: list[str], status: str) -> None:
    """A history no allowed moves could have made is refused."""
    with pytest.raises(LedgerError, match="history"):
        Finding.from_dict(_finding(history=history, status=status))


@pytest.mark.AC22
def test_b2_a_real_path_and_an_old_entry_without_history_are_read() -> None:
    """A legal path reads; an entry written before history existed still reads."""
    Finding.from_dict(_finding(history=["open", "disputed", "upheld"], status="resolved"))
    Finding.from_dict(_finding(status="resolved"))


# N1: a line separator inside a value cannot split an export line.
@pytest.mark.AC45
def test_n1_a_line_separator_stays_inside_its_line(example_repo: Path) -> None:
    """U+2028 in a value is escaped, so one record stays one line."""
    source = FakeSource()
    source.comment(12, RECORD.format(turns="1").replace("turns=1", "prompt=a%E2%80%A8b turns=1"))
    out = example_repo / "export.jsonl"
    run_export(
        source,
        project=load_project(example_repo),
        approvers=frozenset({"the-owner"}),
        trusted=TRUSTED,
        out=out,
    )
    (line,) = out.read_text(encoding="utf-8").splitlines()
    assert json.loads(line)["fields"]["prompt"] == "a" + chr(0x2028) + "b"


# N2: a harness version that looks like a spreadsheet formula is stored as plain text.
@pytest.mark.AC32
def test_n2_harness_versions_cannot_be_a_formula(example_repo: Path) -> None:
    """A harness version starting with = gets a leading quote in the CSV."""
    source = FakeSource()
    source.comment(12, RECORD.format(turns="1").replace("turns=1", "harness==HYPERLINK(x)"))
    out = example_repo / "prs.csv"
    run_metrics(
        source,
        project=load_project(example_repo),
        approvers=frozenset({"the-owner"}),
        trusted=TRUSTED,
        out=out,
    )
    assert ",'=HYPERLINK(x)," in out.read_text(encoding="utf-8")


# N4: "made blocking" only counts for a finding the command could still change.
@pytest.mark.AC45
@pytest.mark.parametrize("status", ["resolved", "dismissed"])
def test_n4_block_on_a_closed_finding_is_not_a_judgement(status: str) -> None:
    """block on a resolved or dismissed finding changes nothing, so it is no judgement."""
    history = ("open", "disputed") if status == "dismissed" else ("open", "accepted")
    finding = Finding.from_dict(_finding(history=list(history), status=status))
    comments = (Comment(id=1, body="block R1", author="the-owner"),)
    assert "made blocking" not in judgements(finding, comments, frozenset({"the-owner"}))


# N7: only the owner's own comments judge, whatever account posts.
@pytest.mark.AC45
@pytest.mark.parametrize("author", [BOT, "github-actions[bot]", "someone-else"])
def test_n7_only_the_owner_judges(author: str) -> None:
    """Verdicts and block commands from anyone but the owner, Apps included, are ignored."""
    finding = Finding.from_dict(_finding())
    comments = (
        Comment(id=1, body="valid R1", author=author),
        Comment(id=2, body="block R1", author=author),
    )
    assert judgements(finding, comments, frozenset({"the-owner"})) == []


@pytest.mark.AC45
def test_n7_a_quoted_marker_is_not_counted_as_malformed(example_repo: Path) -> None:
    """Text that only quotes a marker is not a broken record."""
    source = FakeSource()
    source.comment(12, "We discussed " + RECORD.format(turns="x") + " earlier.")
    outcome = run_export(
        source,
        project=load_project(example_repo),
        approvers=frozenset({"the-owner"}),
        trusted=TRUSTED,
        out=example_repo / "export.jsonl",
    )
    assert "Skipped 0 malformed records." in outcome.stdout


@pytest.mark.AC45
def test_n7_the_ledger_decision_comes_before_the_owners_verdict() -> None:
    """Judgements come in a fixed order: ledger decisions, then the owner's verdict."""
    finding = Finding.from_dict(_finding(history=["open", "disputed"], status="upheld"))
    comments = (Comment(id=1, body="invalid R1", author="the-owner"),)
    assert judgements(finding, comments, frozenset({"the-owner"})) == ["upheld", "invalid"]


# N3: an owner login that is a bot is refused before anything is read.
@pytest.mark.AC33
def test_n3_a_bot_cannot_be_the_owner(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An owner login ending in [bot] stops the run before anything is read."""
    from vidhi.cli.metrics import main

    monkeypatch.chdir(example_repo)
    monkeypatch.setenv("HARNESS_OWNER", "acme-team[bot]")
    monkeypatch.setenv("VIDHI_AGENT_SLUG", "acme-team")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    # The command reads options now, so give it none instead of pytest's.
    monkeypatch.setattr("sys.argv", ["harness-metrics"])
    with pytest.raises(SystemExit) as stopped:
        main()
    assert stopped.value.code == 2
    assert "bot" in capsys.readouterr().err


@pytest.mark.AC22
@pytest.mark.parametrize(
    ("history", "status"),
    [
        (["open"], "deferred"),
        (["open", "accepted"], "resolved"),
        (["open", "disputed", "upheld"], "resolved"),
        (["open", "disputed"], "dismissed"),
    ],
)
def test_every_allowed_path_is_read(history: list[str], status: str) -> None:
    """Every path Ledger.move can make reads back."""
    Finding.from_dict(_finding(history=history, status=status))
