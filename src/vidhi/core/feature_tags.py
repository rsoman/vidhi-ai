"""Reads the scenarios of a feature file and the tags that apply to each."""

import re
from dataclasses import dataclass, replace

# The tag that says which spec a scenario belongs to: @spec-007, in any case.
SPEC_TAG = re.compile(r"@spec-(\d+)", re.IGNORECASE)
# Gherkin keywords (English only) whose line starts a scenario, or an outline's example rows.
SCENARIO_KEYWORDS = ("Scenario Outline:", "Scenario Template:", "Scenario:", "Example:")
EXAMPLES_KEYWORDS = ("Examples:", "Scenarios:")


@dataclass(frozen=True)
class Scenario:
    """One scenario: its file and the line of its keyword, its name, the specs it belongs to, and
    its own tags (criterion tags count only from here, never from the Feature or Rule)."""

    path: str
    line: int
    name: str
    specs: frozenset[int]
    tags: tuple[str, ...]


def read_scenarios(text: str, path: str) -> list[Scenario]:
    """The scenarios of one feature file with their tags. It reads the file itself, so any test tool
    can be used.
    """
    return _FeatureReader(path).read(text)


class _FeatureReader:
    """Reads a feature file line by line and collects its scenarios."""

    def __init__(self, path: str) -> None:
        """Start with no tags and no scenarios, for the file at path."""
        self.path = path
        self.scenarios: list[Scenario] = []
        self.pending: list[str] = []
        self.feature: list[str] = []
        self.rule: list[str] = []
        self.fence: str | None = None

    def read(self, text: str) -> list[Scenario]:
        """Go through every line of the file and return the scenarios found."""
        for number, raw in enumerate(text.splitlines(), start=1):
            self._line(number, raw.strip())
        return self.scenarios

    def _line(self, number: int, line: str) -> None:
        """Handle one line: skip doc strings and comments, collect tags, or read a keyword."""
        if self.fence is not None:
            # Inside a doc string only its closing fence matters.
            if line.startswith(self.fence):
                self.fence = None
        elif line.startswith(('"""', "```")):
            # A fence that opens and closes on one line leaves no doc string open.
            self.fence = None if line.count(line[:3]) >= 2 else line[:3]
        elif not line or line.startswith("#"):
            return
        elif line.startswith("@"):
            self.pending += [word for word in line.split("#", 1)[0].split() if word.startswith("@")]
        else:
            self._keyword(number, line)

    def _keyword(self, number: int, line: str) -> None:
        """Give the waiting tags to this line if it starts a feature, rule or scenario. Otherwise
        drop them.
        """
        if line.startswith("Feature:"):
            self.feature, self.rule = self.pending, []
        elif line.startswith("Rule:"):
            self.rule = self.pending
        elif line.startswith(SCENARIO_KEYWORDS):
            self._scenario(number, line)
        elif line.startswith(EXAMPLES_KEYWORDS) and self.scenarios:
            self._examples()
        self.pending = []

    def _scenario(self, number: int, line: str) -> None:
        """Add the scenario this line starts, with its own tags and the specs it belongs to."""
        keyword = next(word for word in SCENARIO_KEYWORDS if line.startswith(word))
        specs = _spec_numbers([*self.feature, *self.rule, *self.pending])
        name = line[len(keyword) :].strip()
        self.scenarios.append(Scenario(self.path, number, name, specs, tuple(self.pending)))

    def _examples(self) -> None:
        """Give the scenario outline above these example rows the tags written on the rows."""
        last = self.scenarios[-1]
        self.scenarios[-1] = replace(
            last,
            specs=last.specs | _spec_numbers(self.pending),
            tags=last.tags + tuple(self.pending),
        )


def _spec_numbers(tags: list[str]) -> frozenset[int]:
    """The spec numbers the @spec-NNN tags name, as numbers, so @spec-7 and @spec-007 agree."""
    return frozenset(int(match.group(1)) for tag in tags if (match := SPEC_TAG.fullmatch(tag)))
