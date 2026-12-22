"""Finds out whether a folder already holds code, so setup can name the onboarding step."""

from pathlib import Path

from vidhi.adapters.git import run_git

# File endings that mean program code. A project of other languages is simply not detected, and
# setup then says nothing about the step.
CODE_ENDINGS = (
    ".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".kt", ".rb", ".php", ".cs",
    ".swift", ".c", ".cc", ".cpp", ".h", ".scala", ".sh",
)  # fmt: skip


def has_existing_code(root: Path) -> bool:
    """Whether the repository holds any code file, tracked or new."""
    listed = run_git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    return any(path.endswith(CODE_ENDINGS) for path in listed.split("\0"))
