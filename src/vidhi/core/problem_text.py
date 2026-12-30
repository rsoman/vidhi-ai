"""One problem of a review, written so that the owner can decide from it alone."""

import re

from vidhi.core.commands import DEFER, DISMISS, UPHOLD
from vidhi.core.ledger import Finding
from vidhi.core.plain_words import PlainWords
from vidhi.core.steps import PLAN_CHALLENGE

# The most characters a text about a problem shows.
LONGEST = 400
NO_WORDS = "The team wrote no plain explanation."
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def in_sentences(text: str, limit: int = LONGEST) -> tuple[str, bool]:
    """The text up to its last whole sentence within the limit, and whether more follows. A first
    sentence longer than the limit is kept whole."""
    words = " ".join(text.split())
    if len(words) <= limit:
        return words, False
    shown = ""
    for sentence in SENTENCE_END.split(words):
        joined = f"{shown} {sentence}".strip()
        if shown and len(joined) > limit:
            break
        shown = joined
    return shown, shown != words


def title_of(finding: Finding) -> str:
    """The finding's title, or its first sentence when it has none."""
    if finding.plain and finding.plain.title:
        return finding.plain.title
    return in_sentences(finding.evidence, LONGEST)[0].split(". ")[0]


def explain(finding: Finding, findings_url: str = "", way: str = "") -> str:
    """The problem with its id and title, what happens, why it matters, what the team proposes and
    one line for each command that rules on it. way "dismiss" gives only the comment that goes on
    without the finding."""
    words = finding.plain or PlainWords()
    lines = [f"**{finding.id}: {title_of(finding)}**"]
    if words.what_happens or words.why_it_matters or words.what_should_happen:
        lines += _parts(words, findings_url)
    else:
        text, cut = in_sentences(finding.evidence)
        lines += [f"- {text}", f"- {NO_WORDS}"]
        if cut:
            lines.append(f"- {where_whole(findings_url)}")
    lines += [f"- {line}" for line in command_lines(finding, way)]
    return "\n".join(lines)


def _parts(words: PlainWords, findings_url: str) -> list[str]:
    """The lines for the plain words that were written, with where the whole text is when one
    of them was shortened."""
    named = (
        ("What happens", words.what_happens),
        ("Why it matters", words.why_it_matters),
        ("The team proposes", words.what_should_happen),
    )
    lines: list[str] = []
    shortened = False
    for name, value in named:
        if value:
            text, cut = in_sentences(value)
            lines.append(f"- {name}: {text}")
            shortened = shortened or cut
    if shortened:
        lines.append(f"- {where_whole(findings_url)}")
    return lines


def where_whole(findings_url: str) -> str:
    """The sentence that says where a shortened text is whole."""
    where = f": {findings_url}" if findings_url else ""
    return f"The whole text is in the findings list{where}."


def command_lines(finding: Finding, way: str = "") -> list[str]:
    """The comments that rule on a finding, each with what it does."""
    fid = finding.id
    dismiss = f"Comment `{DISMISS.word} {fid}`"
    uphold = f"Comment `{UPHOLD.word} {fid}`"
    if way == "dismiss":
        return [f"{dismiss} and the team goes on without it."]
    if finding.status == "disputed":
        return [f"{uphold} and the team fixes it.", f"{dismiss} and it stays as it is."]
    if finding.step == PLAN_CHALLENGE:
        return [f"{dismiss} and the plan goes on without it."]
    if finding.asks_owner:
        return [f"{dismiss} and it stays as it is.", f"{uphold} and the team undoes it."]
    return [f"Comment `{DEFER.word} {fid}` and it is put off to an issue of its own."]
