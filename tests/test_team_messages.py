"""Every team message says what was found and what to do (spec 074)."""

import ast
from dataclasses import replace
from pathlib import Path

import pytest

from tests.test_pipeline import OWNER, Hub, context, hub, step
from tests.test_pipeline_moves import APPROVED, CHECKED, FROZEN, finding, run
from tests.test_which_step_runs import Claude, nothing, record, reviewing, status
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.ledger import Finding
from vidhi.core.next_step import Stop, for_computer, for_pipeline, team_asks
from vidhi.core.phases import done_lines, phase_lines
from vidhi.core.pipeline import Move, PrState
from vidhi.core.plain_words import PlainWords
from vidhi.core.problem_text import explain, in_sentences
from vidhi.core.status_comment import behind_text, running_text, stopped_text, waiting_text
from vidhi.core.team_message import DONE, WORKING, YOUR_TURN, done, working
from vidhi.services.pipeline_merged import mark_merged
from vidhi.services.pipeline_run import abort, claim
from vidhi.services.status_comment import set_totals

__all__ = ["context", "hub"]

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "vidhi"
LINK = "https://github.com/acme/example/issues/2#issuecomment-5"
WORDS = PlainWords(
    title="Saving twice loses the first save",
    in_short="A second save replaces the first one.",
    what_happens="Press Save twice and only one entry is kept.",
    why_it_matters="A person loses work without being told.",
    what_should_happen="Both saves are kept.",
    done_when="Saving twice shows two entries.",
)
SENTENCE = "This sentence has exactly forty five characters. "


def explained(finding_id: str = "R3", status: str = "disputed", **changes: object) -> Finding:
    """A finding with plain words."""
    return replace(finding(finding_id, status), plain=WORDS, **changes)


def first_line(message: str) -> str:
    """The first line of a message."""
    return message.splitlines()[0]


@pytest.mark.spec074_AC1
def test_every_kind_of_message_starts_with_one_of_three_lines() -> None:
    stop = Stop(("Comment `/run-next` to carry on.",))
    assert first_line(for_pipeline(stop)) == YOUR_TURN
    assert first_line(for_computer(stop, 7)) == YOUR_TURN
    assert first_line(working("Queued behind #3.")) == WORKING
    assert first_line(done()) == DONE
    assert (YOUR_TURN, WORKING, DONE) == (
        "Your turn.",
        "The team is working. Do nothing.",
        "Done.",
    )


@pytest.mark.spec074_AC1
def test_the_status_texts_start_with_a_state() -> None:
    assert first_line(running_text("review", "")) == WORKING
    assert first_line(behind_text(3)) == WORKING
    assert first_line(waiting_text(LINK)) == YOUR_TURN
    assert first_line(stopped_text(LINK)) == YOUR_TURN


@pytest.mark.spec074_AC1
def test_a_queue_note_and_a_stop_on_github_start_with_a_state(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_issue(5, "ai:pipeline")
    hub.queued(1)
    hub.add_pr(2, 1)
    step(context, Claude(), [])
    stops = [c.body for c in hub.comments(2) if "What you do now" in c.body]
    assert stops
    assert all(first_line(body) == YOUR_TURN for body in stops)


@pytest.mark.spec074_AC1
def test_every_comment_the_harness_posts_is_a_team_message_or_listed() -> None:
    """A call of create_comment in services/ is allowed only in the functions listed here, which
    post run records, reports, notes for the team and the interview. Any other comment is a team
    message and goes through post_team, which needs a state."""
    listed = {
        ("architecture_raise.py", "_answer"),
        ("architecture_review.py", "post_draft"),
        ("design_comments.py", "pin_approved_design"),
        ("interview.py", "_refuse_early_create"),
        ("interview.py", "_post_draft"),
        ("interview.py", "_refuse_draft"),
        ("interview_create.py", "note"),
        ("interview_create.py", "_keep_original"),
        ("interview_create.py", "_say_done"),
        ("new_tests.py", "check_new_tests"),
        ("one_comment.py", "keep_comment"),
        ("page_status.py", "run_page_status"),
        ("plan.py", "pin_approved_plan"),
        ("plan_refusal.py", "refuse_plan"),
        ("questions.py", "_keep_count"),
        ("questions.py", "_post"),
        ("plan_challenge.py", "close_challenge"),
        ("review.py", "post_fork_note"),
        ("review.py", "review_on_github"),
        ("review.py", "_note"),
        ("self_check.py", "check_self_check"),
        ("spec_standing.py", "note_spec_approval"),
        ("status_comment.py", "_write"),
        ("team_github.py", "comment"),
        ("test_dispute.py", "raise_dispute"),
        ("team_post.py", "post_team"),
        ("ticket_totals.py", "post_run_record"),
    }
    found: set[tuple[str, str]] = set()
    for path in sorted((SOURCE / "services").glob("*.py")):
        for function in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(function, ast.FunctionDef):
                continue
            for call in ast.walk(function):
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute):
                    named = call.func.attr == "create_comment"
                    if named:
                        found.add((path.name, function.name))
    assert sorted(found - listed) == []


@pytest.mark.spec074_AC2
def test_only_a_your_turn_message_names_a_comment() -> None:
    assert "Comment `/run-next`" in for_pipeline(Stop((), "x"))
    assert "Comment" not in working("Queued behind #3.")
    assert "Comment" not in done("The totals are below.")


@pytest.mark.spec074_AC3
def test_a_problem_has_its_parts_in_order_and_a_line_for_each_command() -> None:
    text = explain(explained("R3", "disputed"))
    order = [
        "R3: Saving twice loses the first save",
        "What happens: Press Save twice and only one entry is kept.",
        "Why it matters: A person loses work without being told.",
        "The team proposes: Both saves are kept.",
        "Comment `/uphold R3` and the team fixes it.",
        "Comment `/dismiss R3` and it stays as it is.",
    ]
    positions = [text.index(part) for part in order]
    assert positions == sorted(positions)


@pytest.mark.spec074_AC3
def test_the_command_lines_follow_the_kind_of_problem() -> None:
    owner = explain(explained("R4", "open", owner_decides=True))
    assert "Comment `/dismiss R4` and it stays as it is." in owner
    assert "Comment `/uphold R4` and the team undoes it." in owner
    plan = explain(replace(explained("R1", "open"), id="P1", step="plan-challenge"))
    assert "Comment `/dismiss P1` and the plan goes on without it." in plan
    assert "/uphold" not in plan
    open_one = explain(explained("R5", "accepted"))
    assert "Comment `/defer R5` and it is put off to an issue of its own." in open_one


@pytest.mark.spec074_AC3
def test_a_stop_shows_each_problem_explained_with_its_commands() -> None:
    message = for_pipeline(
        Stop(("Comment `/fix` to allow one more round.",), problems=(explained(),))
    )
    assert message.index("Saving twice loses the first save") > message.index("/fix")
    assert "Comment `/uphold R3` and the team fixes it." in message


@pytest.mark.spec074_AC4
@pytest.mark.parametrize(
    "skill", ["review", "bug-check", "qa", "plan-challenge", "review-tests", "spec-review"]
)
def test_the_reviewers_are_told_to_write_what_the_owner_reads(skill: str) -> None:
    text = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    assert "what the owner reads" in text
    assert "`what_happens` with one example" in text


@pytest.mark.spec074_AC5
def test_a_long_text_stops_after_a_whole_sentence_and_never_ends_in_dots() -> None:
    text = SENTENCE * 20
    shortened, cut = in_sentences(text, 400)
    assert cut
    assert shortened.endswith(".")
    assert len(shortened) <= 400
    assert not shortened.endswith("...")
    assert text.startswith(shortened)


@pytest.mark.spec074_AC5
def test_a_text_that_fits_is_kept_whole_and_a_long_sentence_is_not_cut() -> None:
    assert in_sentences("Short one. Two.", 400) == ("Short one. Two.", False)
    long_sentence = "word " * 100 + "end."
    shortened, cut = in_sentences(long_sentence + " More follows.", 400)
    assert shortened == long_sentence
    assert cut


@pytest.mark.spec074_AC5
def test_a_stop_says_where_the_whole_text_is() -> None:
    long = replace(finding("R9", "disputed"), evidence=SENTENCE * 20)
    message = for_pipeline(Stop((), problems=(long,), findings_url=LINK))
    assert f"The whole text is in the findings list: {LINK}" in message
    assert "..." not in message


@pytest.mark.spec074_AC6
def test_a_problem_without_plain_words_keeps_its_text_and_its_commands() -> None:
    bare = replace(finding("R2", "disputed"), evidence="The total is wrong. It adds twice.")
    text = explain(bare)
    assert "The total is wrong. It adds twice." in text
    assert "The team wrote no plain explanation." in text
    assert "Comment `/uphold R2`" in text
    assert "Comment `/dismiss R2`" in text


@pytest.mark.spec074_AC7
def test_a_stop_never_pastes_the_teams_whole_last_answer() -> None:
    last = SENTENCE * 40
    stop = team_asks(("ai:stuck",), last, lambda: "1 yes") or Stop(())
    assert last not in for_pipeline(stop)
    assert SENTENCE * 20 not in for_pipeline(stop)


@pytest.mark.spec074_AC7
def test_a_quiet_stop_shows_the_last_answer_in_whole_sentences_or_says_there_is_none() -> None:
    quiet = Move(None, Stop(("Comment `/run-next` to carry on.",)), quiet=True)
    shown = quiet.with_last(SENTENCE * 40).message
    assert SENTENCE * 40 not in shown
    assert "..." not in shown
    none = Move(None, Stop(("Comment `/run-next` to carry on.",), run_url=LINK), quiet=True)
    assert f"The team stopped and gave no reason. Its run: {LINK}" in none.with_last("").message


@pytest.mark.spec074_AC8
def test_too_many_problems_are_named_when_they_do_not_fit_one_comment() -> None:
    words = PlainWords(**{name: "x" * 290 + "." for name in PlainWords.__dataclass_fields__})
    many = tuple(replace(explained(f"R{n}"), plain=words) for n in range(1, 81))
    message = for_pipeline(Stop(("Comment `/fix`.",), problems=many, findings_url=LINK))
    assert len(message) < 60_500
    assert "R1: " in message
    assert f"R80: {words.title}" in message
    assert f"The others are in the findings list: {LINK}" in message
    assert message.count("What happens:") < 80


PLAN_WAITS = replace(APPROVED, plan_approved=False, plan_challenged=True)


@pytest.mark.spec074_AC9
def test_the_phase_list_shows_where_each_phase_stands() -> None:
    spec_wait = PrState(spec_approved=False, head="h", spec_pr=True)
    assert phase_lines(spec_wait, waiting=True) == [
        "Spec: needs your approval",
        "Plan: not started",
        "Tests: not started",
        "Code: not started",
    ]
    assert phase_lines(PLAN_WAITS, waiting=True)[:2] == [
        "Spec: approved",
        "Plan: needs your approval",
    ]
    working_tests = replace(APPROVED, records=[run("tests")])
    assert phase_lines(working_tests, running="review-tests")[2:] == [
        "Tests: working",
        "Code: not started",
    ]
    assert phase_lines(CHECKED, running="qa")[2:] == ["Tests: done", "Code: working"]
    assert phase_lines(CHECKED, ready=True)[3] == "Code: done"


@pytest.mark.spec074_AC9
def test_a_plan_that_needs_no_approval_and_a_bug_are_shown_as_they_are() -> None:
    no_review = replace(APPROVED, plan_review=False, plan_approved=False)
    assert "Plan: not needed" in phase_lines(no_review)
    bug = replace(CHECKED, bug=True)
    assert [line.split(":")[0] for line in phase_lines(bug)] == ["Tests", "Code"]


@pytest.mark.spec074_AC9
def test_the_status_comment_shows_the_phase_list(hub: Hub, context: PrContext[Hub]) -> None:
    reviewing(hub)
    claim(context, 0, hops=0, dispatch=nothing)
    shown = status(hub, 2)
    assert "Tests: done" in shown
    assert "Code: working" in shown
    assert "Spec:" not in shown


@pytest.mark.spec074_AC10
def test_a_merge_makes_the_status_done_on_the_pr_and_its_issue(
    hub: Hub, context: PrContext[Hub]
) -> None:
    reviewing(hub)
    claim(context, 0, hops=0, dispatch=nothing)
    set_totals(context, 2, "3 runs, 5 min 0 s, 20 turns, estimated cost $0.40", hub_log())
    hub.merged["sha9"] = [2]
    mark_merged(context, "sha9")
    for number in (1, 2):
        shown = status(hub, number)
        assert first_line(shown) == DONE
        assert "Code: done" in shown
        assert "Comment" not in shown
    assert "3 runs, 5 min 0 s, 20 turns" in status(hub, 2)


@pytest.mark.spec074_AC10
def test_a_push_with_no_merged_pr_changes_nothing(hub: Hub, context: PrContext[Hub]) -> None:
    reviewing(hub)
    claim(context, 0, hops=0, dispatch=nothing)
    before = status(hub, 2)
    mark_merged(context, "sha-direct")
    assert status(hub, 2) == before


@pytest.mark.spec074_AC10
def test_a_merged_pr_the_team_never_worked_on_gets_no_comment(
    hub: Hub, context: PrContext[Hub]
) -> None:
    reviewing(hub)
    hub.merged["sha8"] = [2]
    mark_merged(context, "sha8")
    assert not [c for c in hub.comments(2) if DONE in c.body]


@pytest.mark.spec074_AC5
def test_a_shortened_plain_part_says_where_the_whole_text_is() -> None:
    long = " ".join(f"Sentence number {n} is here." for n in range(40))
    shown = explain(replace(explained(), plain=replace(WORDS, what_happens=long)), LINK)
    assert "..." not in shown
    assert f"The whole text is in the findings list: {LINK}." in shown


@pytest.mark.spec074_AC10
def test_done_lines_are_all_finished() -> None:
    assert done_lines(CHECKED) == ["Spec: approved", "Plan: approved", "Tests: done", "Code: done"]
    assert done_lines(replace(CHECKED, plan_review=False, plan_approved=False))[1] == (
        "Plan: not needed"
    )


@pytest.mark.spec074_AC11
def test_a_dead_run_asks_the_owner_to_start_it_again(hub: Hub, context: PrContext[Hub]) -> None:
    reviewing(hub)
    claim(context, 0, hops=0, dispatch=nothing)
    abort(context, 1, dispatch=nothing)
    shown = status(hub, 2)
    assert first_line(shown) == YOUR_TURN
    assert "Now:" not in shown


@pytest.mark.spec074_AC11
def test_switching_the_pipeline_off_asks_the_owner(hub: Hub, context: PrContext[Hub]) -> None:
    reviewing(hub)
    claim(context, 0, hops=0, dispatch=nothing)
    claim(context, 1, hops=0, dispatch=nothing, enabled=False)
    shown = status(hub, 2)
    assert YOUR_TURN in shown
    assert "Now:" not in shown
    switched = [c.body for c in hub.comments(2) if "Comment `/run-next`" in c.body]
    assert switched


@pytest.mark.spec074_AC12
def test_a_phase_that_cannot_be_read_is_named_and_not_guessed(
    hub: Hub, context: PrContext[Hub], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: object, **_kwargs: object) -> PrState:
        raise GitHubError("records unreadable")

    monkeypatch.setattr("vidhi.services.status_phases.read_state", broken)
    reviewing(hub)
    claim(context, 0, hops=0, dispatch=nothing)
    shown = status(hub, 2)
    assert "Now:" in shown
    assert "Not known: Tests, Code, because records unreadable." in shown
    assert "Tests: done" not in shown


def hub_log() -> "Outcome":
    """A log nobody reads."""
    return Outcome()


from vidhi.core.outcome import Outcome  # noqa: E402

_ = (FROZEN, OWNER, record)
