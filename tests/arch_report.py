"""A well-formed architecture report and helpers to break it, shared by the architecture tests."""

FILES = ("src/a.py", "src/b.py", "src/c.ts")

GOOD = """## Verdict
The codebase is mostly sound. The biggest problem is that the services layer reads the environment.

## Coverage
Read 3 of 3 source files.

## Checks
Layer check: passed on main. File sizes: passed on main.

## Parts
| Part | Purpose | Layer | Mixed |
|---|---|---|---|
| src/a.py | Reads input | entry | no |
| src/b.py | Decides things | services | yes |

## Findings
### A1: Environment read in a service
- Impact: high
- Files: src/b.py
- Breaks: rules/core/architecture.md, only wiring reads the environment
- Evidence: src/b.py line 12 calls os.environ.get
- Confidence: high
- Cost: S, one afternoon
- Status: new

### A2: Two copies of the git call
- Impact: medium
- Files: src/a.py, src/b.py
- Breaks: one adapter per outside system
- Evidence: the same subprocess call appears in both files
- Confidence: medium
- Cost: M, a day
- Status: new

## Keep
- Small functions with a docstring each.
"""


def replace(text: str, old: str, new: str) -> str:
    """text with old replaced by new; fails loudly when old is not there, so a test cannot pass by
    changing nothing."""
    assert old in text, old
    return text.replace(old, new)
