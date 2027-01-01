"""The parts a plan and a walkthrough need, so a reader can follow the design behind them."""

import re

from vidhi.core.named_parts import Part, part_problems, read_parts
from vidhi.core.risks import PLAN_LINE
from vidhi.core.rules import no_rules_sentence

# The first page of a plan, which the owner reads and approves.
OWNER_PAGE = "For the owner"
PAGE_PARTS = (
    "The problem",
    "How it will work",
    "What you see, risk and pay",
    "Choices",
    "Not tried",
)
# The most words the owner's page may have.
MOST_PAGE_WORDS = 400
# How the message about a page with too many words starts.
LONG_PAGE = "The owner's page has"
# The rest of the plan, for whoever builds it. A small change needs only some of it.
BUILD_SHEET = "Build sheet"
EXPLAINING = (
    "How it works",
    "Approaches",
    "The choice",
    "Design",
    "What could break it",
    "Reuse",
    "Walkthrough of one case",
    "Rules applied",
    "Parts",
)
SMALL_EXPLAINING = ("The choice", "Reuse")
BUILDING = ("Promises", "Changes", "Tests")
# The list of risks sits on the owner's page. Its lines of risks are not counted.
RISK_LIST = "Accepted risks"
WALKTHROUGH_PARTS = (
    "What you can do now",
    "How it works",
    "Decisions and trade-offs",
    "What could break it",
    "Tests",
    "Asks for you",
    "Where to look",
)
# The most files a walkthrough points the owner to.
MOST_FILES = 10
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
# The notes the harness reads, which a reader of the page does not see.
HIDDEN = re.compile(r"<!--.*?-->", re.DOTALL)


def plan_problems(
    text: str, *, small: bool, no_rules: tuple[str, ...] = (), redo: bool = False
) -> list[str]:
    """What is wrong with a plan: missing headings, their order, a page that is too long and a
    technology without rules that the page does not mention."""
    explaining = SMALL_EXPLAINING if small else EXPLAINING
    needed = (OWNER_PAGE, BUILD_SHEET, *explaining, *BUILDING)
    parts = _parts(text)
    page = [part for part in _page(text) if part.level == 3]
    missing = [OWNER_PAGE] if not _filled(parts, OWNER_PAGE) else []
    missing += [name for name in PAGE_PARTS if not _filled(page, name)]
    if not any(part.name == BUILD_SHEET for part in parts):
        missing.append(BUILD_SHEET)
    missing += [name for name in needed[2:] if not _filled(parts, name)]
    # A plan revised after the tests says which tests are written again.
    if redo and not _filled(parts, "Tests to redo"):
        missing.append("Tests to redo")
    problems = [f"Missing: {', '.join(missing)}"] if missing else []
    problems += _out_of_order(page, PAGE_PARTS) + _out_of_order(parts, needed)
    problems += _early_parts(parts, explaining)
    untried = " ".join(part.text for part in page if part.name == "Not tried")
    # A sentence may be wrapped over two lines.
    said = " ".join(untried.split())
    problems += [
        f'The owner\'s page does not say "{no_rules_sentence(name)}"'
        for name in no_rules
        if no_rules_sentence(name) not in said
    ]
    words = page_words(text)
    if words > MOST_PAGE_WORDS:
        problems.append(f"{LONG_PAGE} {words} words and the limit is {MOST_PAGE_WORDS}")
    return problems


def page_words(text: str) -> int:
    """The words on the owner's page, headings included. The lines of risks are not counted."""
    count = 0
    for part in _page(text):
        if part.name == RISK_LIST:
            said = PLAN_LINE.sub("", part.text)
        else:
            said = f"{part.name} {part.text}"
        count += len(said.split())
    return count


def _page(text: str) -> list[Part]:
    """The owner's page: its heading and each one after it, up to the build sheet."""
    parts = read_parts(HIDDEN.sub("", text), levels=(2, 3))
    names = [part.name if part.level == 2 else "" for part in parts]
    if OWNER_PAGE not in names:
        return []
    start = names.index(OWNER_PAGE)
    end = names.index(BUILD_SHEET, start) if BUILD_SHEET in names[start:] else len(parts)
    return parts[start:end]


def _filled(parts: list[Part], name: str) -> bool:
    """Whether a part with this name has something under it."""
    return any(part.name == name and part.text for part in parts)


def _out_of_order(parts: list[Part], order: tuple[str, ...]) -> list[str]:
    """Each known part that comes after one it should come before."""
    found = [part.name for part in parts if part.name in order]
    return [
        f'"{name}" is out of order'
        for at, name in enumerate(found)
        if any(order.index(earlier) > order.index(name) for earlier in found[:at])
    ]


def walkthrough_problems(text: str) -> list[str]:
    """What is wrong with a walkthrough."""
    parts = [part for part in _parts(text) if part.name in WALKTHROUGH_PARTS]
    problems = part_problems(parts, order=WALKTHROUGH_PARTS)
    files = _files_named(parts)
    if files > MOST_FILES:
        problems.append(f'"Where to look" names {files} files, at most {MOST_FILES}')
    return problems


def _parts(text: str) -> list[Part]:
    """The parts a reader sees."""
    return read_parts(HIDDEN.sub("", text), levels=(2,))


def _early_parts(parts: list[Part], explaining: tuple[str, ...]) -> list[str]:
    """Each other section that comes before the explaining parts of the build sheet are over."""
    last = max((n for n, part in enumerate(parts) if part.name in explaining), default=0)
    known = (OWNER_PAGE, BUILD_SHEET, RISK_LIST, *EXPLAINING)
    return [
        f'"{part.name}" comes before the build detail is over'
        for part in parts[:last]
        if part.name not in known
    ]


def _files_named(parts: list[Part]) -> int:
    """How many files "Where to look" lists, one to a line."""
    where = next((part.text for part in parts if part.name == "Where to look"), "")
    lines = where.splitlines()
    listed = [line for line in lines if LIST_ITEM.match(line)]
    return len(listed or [line for line in lines if line.strip()])
