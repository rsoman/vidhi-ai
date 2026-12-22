"""harness-secret-scan: fails a PR whose added lines look like they hold a secret."""

from pathlib import Path

from vidhi.adapters.git import diff_text, lines
from vidhi.core.secret_scan import SECRET_VALUES, SecretHit


def scan_added_lines(repo: Path, *, base: str, head: str) -> list[SecretHit]:
    """Every added line that holds something like a secret. Removed lines are skipped, because
    removing a secret is the fix.
    """
    diff = diff_text(repo, base, head, from_merge_base=True)
    hits: list[SecretHit] = []
    for line in lines(diff):
        if not line.added:
            continue
        for kind, pattern in SECRET_VALUES:
            if pattern.search(line.text):
                hits.append(SecretHit(line.file, line.number, kind))
                break
    return hits
