"""Reads an approver's /add-rule comment and says where the new rule goes."""

import hashlib
import unicodedata
from dataclasses import dataclass

from vidhi.core.commands import ADD_RULE
from vidhi.core.rules import PROJECT_RULES

# The technology word for a rule that holds for every project file.
ALL = "all"
LONGEST = 300
# The branch of every rule pull request starts with this.
BRANCH = "vidhi/add-rule-"
HOW = f"Write it as `{ADD_RULE.word} <technology or all> <the rule>`."


@dataclass(frozen=True)
class RuleRequest:
    """One rule to add: the technology it is for, and its words."""

    technology: str
    text: str

    @property
    def line(self) -> str:
        """The line the rule file gets. An added rule always blocks."""
        return f"- **B** {self.text}"

    @property
    def branch(self) -> str:
        """The branch for this rule, the same each time the same rule is asked for."""
        words = f"{self.technology}\n{self.text}".encode()
        return BRANCH + hashlib.sha256(words).hexdigest()[:12]


def read_request(body: str, stack: tuple[str, ...]) -> RuleRequest | str:
    """The rule a comment asks for, or why it cannot be added."""
    lines = body.strip().splitlines()
    parts = lines[0].split(maxsplit=2) if lines else []
    if len(parts) < 3:
        return HOW
    technology, text = parts[1], parts[2].strip()
    if len(lines) > 1:
        return f"Keep it to one line. {HOW}"
    if len(text) > LONGEST:
        return f"The rule is over {LONGEST} characters."
    if "<!--" in text or any(unicodedata.category(letter)[0] == "C" for letter in text):
        return "The rule holds hidden characters or a comment mark."
    if technology != ALL and technology not in stack:
        known = ", ".join((*stack, ALL))
        return f"`{technology}` is not a technology of this project. Use one of: {known}."
    return RuleRequest(technology, text)


def rule_name(technology: str) -> str:
    """The rule a technology's line belongs to; a rule for all goes with the layer rules."""
    return "core/architecture.md" if technology == ALL else f"stack/{technology}.md"


def target_file(technology: str, *, replaced: bool, generic: bool) -> str:
    """The file under the project's rules folder that gets the line. replaced says the project has
    its own copy of the rule, generic says the harness has one to add to."""
    name = rule_name(technology)
    if replaced or not generic:
        return name
    return name.removesuffix(".md") + ".extra.md"


def is_rule_change(head_ref: str, files: list[str]) -> bool:
    """Whether a pull request only adds rules through the command."""
    return (
        head_ref.startswith(BRANCH)
        and bool(files)
        and all(path.startswith(f"{PROJECT_RULES}/") for path in files)
    )
